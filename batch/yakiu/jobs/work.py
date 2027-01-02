# 仕様: PRC-backfill, PRC-budget, PRC-stop, PRC-trouble
# 設計: ARC-services, ARC-guards
"""Lambda に頼める仕事。返すものは、公開の記録（GitHub の Actions）に出てもよいものだけにする。"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import date

from yakiu.domain.usage import Place
from yakiu.jobs.aside import take_aside
from yakiu.jobs.awards import collect_awards
from yakiu.jobs.backfill import (
    LAST_SEASON,
    Library,
    Shelf,
    collect,
    tell_new_problems,
)
from yakiu.jobs.duels import collect_duels
from yakiu.jobs.gate import Gate, OverBudgetError
from yakiu.jobs.ingest import Outcome
from yakiu.sources.npb_schedule import schedule_path
from yakiu.store.duels import load_ledger
from yakiu.store.migrate import migrate
from yakiu.store.switches import Source, is_enabled, set_enabled
from yakiu.writer.claude import check

# 1軍の試合がある月。オープン戦から日本シリーズまで
FIRST_MONTH = 3
LAST_MONTH = 11
# 読めるかを見る仕事で取るのは1枚だけ
PROBE_PAGES = 1

type Event = Mapping[str, object]
type Answer = dict[str, object]


class UnknownJobError(ValueError):
    """頼まれた仕事の名前が、一覧にない。"""


@dataclass(frozen=True, slots=True)
class Desk:
    """仕事に使う、外とのやりとり。"""

    gate: Gate
    # 枚数を渡すと、その枚数まで NPB公式のページを取る窓口を返す
    open_pages: Callable[[int], Callable[[str], str]]
    # 取得したページの写しの置き場。本番にだけある
    copies: Shelf | None
    # 件名と中身を、メールで知らせる
    alert: Callable[[str, str], None]
    today: date


def _migrate(desk: Desk, _: Event) -> Answer:
    return {"当てた変更": list(migrate(desk.gate.open()))}


def _usage(desk: Desk, _: Event) -> Answer:
    # 丸めない。少しでも使っていれば0にしない（ARC-guards の「使った量の出し方」）
    used = desk.gate.used()
    return {place.value: {"DPU": x.dpu, "MB": x.storage_bytes / 1e6} for place, x in used.items()}


def _switch(desk: Desk, event: Event) -> Answer:
    source = Source(str(event.get("source")))
    enabled = event.get("enabled")
    if not isinstance(enabled, bool):
        message = "enabled には true か false を渡す"
        raise TypeError(message)
    database = desk.gate.open()
    set_enabled(database, source, enabled=enabled)
    return {source.value: is_enabled(database, source)}


def _probe(desk: Desk, _: Event) -> Answer:
    """NPB公式のページを1枚だけ読めるかを見る。中身は残さず、返しもしない。"""
    _only_in_production(desk)
    # 2027年の1月は、日程のページそのものがなかった（404）。その年の試合のある月に寄せる
    month = min(max(desk.today.month, FIRST_MONTH), LAST_MONTH)
    return {
        "文字の数": len(
            desk.open_pages(PROBE_PAGES)(schedule_path(desk.today.replace(month=month, day=1)))
        )
    }


def _only_in_production(desk: Desk) -> None:
    if desk.gate.here is not Place.PRODUCTION:
        message = "NPB公式を読みに行くのは本番だけ"
        raise PermissionError(message)


def _backfill(desk: Desk, _: Event) -> Answer:
    """昨季の記録を、今日の枚数まで集める。返すのは数と、読めなかった言葉だけ。"""
    _only_in_production(desk)
    if desk.copies is None:
        message = "写しの置き場の名前が渡っていない"
        raise RuntimeError(message)
    library = Library(desk.copies, desk.open_pages, desk.today)
    outcome = Outcome()
    title = f"残せない試合があった（{desk.gate.here}）"
    try:
        database = desk.gate.open()
        # 枚数が少なく、早く終わるので先に読む。合わせて1日の枚数までなのは、library が数える
        years_left = _aside(desk, "相手別の勝敗", lambda: collect_duels(database, library.page))
        awards_left = _aside(desk, "表彰", lambda: collect_awards(database, library.page))
        done = collect(database, library, outcome)
    finally:
        # 途中で止まった回でも、そこまでに残せなかった試合を知らせる
        tell_new_problems(desk.copies, outcome, lambda text: desk.alert(title, text))
    if done.differing:
        desk.alert(f"公式の結果と合わない試合（{desk.gate.here}）", "\n".join(done.differing))
    return {
        "取ったページ": library.taken,
        "残した試合": len(outcome.saved),
        "残せない試合": len(outcome.rejected) + len(outcome.waiting),
        "読めない言葉": sorted(outcome.unknown_words),
        f"{LAST_SEASON.first_part:%-m月%-d日}までの残り": done.left_in_first_part,
        "全部の残り": done.left,
        "公式の結果と合わない試合": len(done.differing),
        "相手別の勝敗の残りの年": years_left,
        "表彰の残りの年": awards_left,
        "勝ち負けの合わない投手": sum(not x.sure for x in load_ledger(database).years),
    }


def _aside(desk: Desk, what: str, take: Callable[[], int]) -> int | None:
    """話に使う分を集め、残りの年の数を返す。"""
    title = f"{what}を読めない（{desk.gate.here}）"
    return take_aside(take, lambda why: desk.alert(title, why))


def _claude(desk: Desk, _: Event) -> Answer:
    """鍵なしで Claude API を呼べるかを見る。返った文は返さない。"""
    usage = check(desk.gate.open_claude()).usage
    return {"入れた量": usage.input_tokens, "出た量": usage.output_tokens}


JOBS: Mapping[str, Callable[[Desk, Event], Answer]] = {
    "migrate": _migrate,
    "usage": _usage,
    "switch": _switch,
    "probe": _probe,
    "claude": _claude,
    "backfill": _backfill,
}


def run(desk: Desk, event: Event) -> Answer:
    """1つの仕事をする。止めたときも、失敗したときも、知らせてから例外を上げる。"""
    name = str(event.get("job"))
    try:
        return _job(name)(_with_share(desk, event), event)
    except OverBudgetError as error:
        desk.alert(f"使った量で止めた（{desk.gate.here}）", f"{name} を始めずに止めた。{error}")
        raise
    except Exception as error:
        kind = type(error).__name__
        desk.alert(f"更新に失敗した（{desk.gate.here}）", f"{name} が {kind} で止まった。{error}")
        raise


def _job(name: str) -> Callable[[Desk, Event], Answer]:
    if name not in JOBS:
        message = f"{name} という仕事はない"
        raise UnknownJobError(message)
    return JOBS[name]


def _with_share(desk: Desk, event: Event) -> Desk:
    share = event.get("share", 1)
    if isinstance(share, bool) or not isinstance(share, int | float):
        message = "share には数を渡す"
        raise TypeError(message)
    return replace(desk, gate=replace(desk.gate, share=share))
