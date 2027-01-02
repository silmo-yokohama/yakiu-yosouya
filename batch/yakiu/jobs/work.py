# 仕様: PRC-backfill, PRC-pitches, PRC-budget, PRC-stop, PRC-trouble
# 設計: ARC-services, ARC-guards
"""Lambda に頼める仕事。返すものは、公開の記録（GitHub の Actions）に出てもよいものだけにする。"""

import json
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta

from yakiu.domain.source import Source
from yakiu.domain.spend import DOLLAR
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
from yakiu.jobs.pitches import take_pitches
from yakiu.jobs.preview import preview
from yakiu.jobs.writing import Studio
from yakiu.sources.npb_schedule import schedule_path
from yakiu.store.copies import ROUTINE_FILE, SITE_FILE, SWITCHES_FILE
from yakiu.store.database import Database
from yakiu.store.forget import forget_records
from yakiu.store.games import finished_between
from yakiu.store.migrate import migrate
from yakiu.store.pages import forget_found, lift_refusal
from yakiu.store.spending import book_for, spent_in_month
from yakiu.store.switches import is_enabled, set_enabled, switches_of
from yakiu.writer.ask import Pen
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
    # スポーツナビのページを1枚ずつ取る窓口。枚数は、呼ぶ側が1日ぶんをまとめて数える
    fetch_sportsnavi: Callable[[str], str]
    # 取得したページの写しの置き場。本番にだけある
    copies: Shelf | None
    # ページの組み立てに渡すデータを、名前を付けて置く。置き場の名前が渡っていなければ空
    put_data: Callable[[str, str], None] | None
    # 打ち切られるまでの秒数
    remaining: Callable[[], float]
    # 件名と中身を、メールで知らせる
    alert: Callable[[str, str], None]
    # AWS の中の記録に1行残す
    note: Callable[[str], None]
    today: date
    now: Callable[[], datetime]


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
    if source is Source.SPORTSNAVI and desk.gate.here is not Place.STAGING:
        # 本番で使い始めるのは T8 で、SilMo さんの OK をもらってから
        message = "スポーツナビのスイッチは検証環境だけ"
        raise PermissionError(message)
    database = desk.gate.open()
    set_enabled(database, source, enabled=enabled)
    if desk.put_data is not None:
        # 書き出し済みのデータにも、次の組み立てから当たるようにする
        now = {x.value: y for x, y in switches_of(database).items()}
        desk.put_data(SWITCHES_FILE, json.dumps(now))
        if not enabled:
            # 予定タスクに渡す分は組み立てを通らず外せないので、次の回が置き直すまで空にする
            desk.put_data(ROUTINE_FILE, "")
    if source is Source.NPB and not enabled and desk.gate.here is Place.STAGING:
        _forget_copied(desk, database)
    if source is Source.SPORTSNAVI:
        if enabled:
            lift_refusal(database, source)
        else:
            forget_found(database, source)
    return {source.value: is_enabled(database, source)}


def _forget_copied(desk: Desk, database: Database) -> None:
    """検証環境に写した記録を、画面に渡したデータと一緒に消す（PRC-stop）。"""
    if desk.put_data is not None:
        # 中身を空にすると、組み立ては架空の見本に戻る
        desk.put_data(SITE_FILE, "")
    forget_records(database, desk.gate.here)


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
    }


def _aside(desk: Desk, what: str, take: Callable[[], int]) -> int | None:
    """話に使う分を集め、残りの年の数を返す。"""
    title = f"{what}を読めない（{desk.gate.here}）"
    return take_aside(take, lambda why: desk.alert(title, why))


def _claude(desk: Desk, _: Event) -> Answer:
    """鍵なしで Claude API を呼べるかを見る。返った文は返さない。"""
    usage = check(desk.gate.open_claude()).usage
    return {"入れた量": usage.input_tokens, "出た量": usage.output_tokens}


def _preview(desk: Desk, event: Event) -> Answer:
    """昨季の1日分の試合を書かせ、検証環境のページに足す。返すのは日付と数と額だけ。"""
    if desk.gate.here is not Place.STAGING:
        message = "試しに書かせるのは検証環境だけ"
        raise PermissionError(message)
    put_data = desk.put_data
    if desk.copies is None or put_data is None:
        message = "写しの置き場か、データの置き場の名前が渡っていない"
        raise RuntimeError(message)
    day = event.get("day")
    wanted = date.fromisoformat(str(day)) if day else None
    database = desk.gate.open()
    # AI の額の月の区切りは、世界標準時で見る
    used_on = desk.now().astimezone(UTC).date()
    before = spent_in_month(database, used_on).total
    pen = Pen(desk.gate.open_claude(), book_for(database, desk.gate.here, used_on))
    studio = Studio(database, pen, desk.remaining, desk.now)
    done = preview(
        *(studio, desk.copies, put_data),
        here=desk.gate.here,
        wanted=wanted,
        more=event.get("more") is True,
    )
    after = spent_in_month(database, used_on).total
    kinds = {"予想": done.predictions, "答え合わせ": done.reviews, "一言": done.comments}
    why = [f"{purpose}: {x}" for purpose, found in pen.misses for x in sorted(found)]
    why += [y for x in kinds.values() for y in x.bare.values()]
    # 返事は公開の記録に出るので、わけは AWS の中の記録にだけ残す
    desk.note(json.dumps({"わけ": Counter(why)}, ensure_ascii=False))
    return {
        "試した日": done.day.isoformat(),
        **{
            name: {
                "書けた": len(x.written),
                "文を外した": len(x.bare),
                "飛ばした": len(x.skipped),
                "時間が足りない": len(x.left),
            }
            for name, x in kinds.items()
        },
        # 上の数と別に数える。ここに入った試合とリーグは、ページには前の文が出る
        "前の文に戻した": len(done.restored),
        # 0になるまで、more を付けて続きを頼む（infra/ci/preview.sh）
        "残り": sum(len(x.left) for x in kinds.values()),
        "確かめを通らなかった回数": len(pen.misses),
        "額（ドル）": (after - before) / DOLLAR,
        "今月の額（ドル）": after / DOLLAR,
    }


def _pitches(desk: Desk, event: Event) -> Answer:
    """昨季の1日分の試合の、選んだ打席の1球ごとの記録を読む。返すのは数と、止めたわけだけ。"""
    if desk.gate.here is not Place.STAGING:
        message = "試しに読むのは検証環境だけ"
        raise PermissionError(message)
    day = date.fromisoformat(str(event.get("day")))
    database = desk.gate.open()
    games = finished_between(database, day, day + timedelta(days=1))
    if not games:
        message = "その日の試合の記録がない"
        raise RuntimeError(message)
    taken = take_pitches(database, desk.fetch_sportsnavi, games, desk.today)
    if taken.alarming:
        desk.alert(f"スポーツナビを読むのを止めた（{desk.gate.here}）", taken.stopped)
    return {
        "読んだページ": taken.pages,
        "残した打席": taken.at_bats,
        "NPB公式と合わない打席": taken.different,
        "途中で止めた": bool(taken.stopped),
    }


JOBS: Mapping[str, Callable[[Desk, Event], Answer]] = {
    "migrate": _migrate,
    "usage": _usage,
    "switch": _switch,
    "probe": _probe,
    "claude": _claude,
    "backfill": _backfill,
    "preview": _preview,
    "pitches": _pitches,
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
