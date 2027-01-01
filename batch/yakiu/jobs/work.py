# 仕様: PRC-budget, PRC-stop, PRC-trouble
# 設計: ARC-services, ARC-guards
"""Lambda に頼める仕事。返すものは、公開の記録（GitHub の Actions）に出てもよいものだけにする。"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import date

from yakiu.domain.usage import Place
from yakiu.jobs.gate import Gate, OverBudgetError
from yakiu.sources.npb_schedule import schedule_path
from yakiu.store.migrate import migrate
from yakiu.store.switches import Source, is_enabled, set_enabled

# 1軍の試合がある月。オープン戦から日本シリーズまで
FIRST_MONTH = 3
LAST_MONTH = 11

type Event = Mapping[str, object]
type Answer = dict[str, object]


class UnknownJobError(ValueError):
    """頼まれた仕事の名前が、一覧にない。"""


@dataclass(frozen=True, slots=True)
class Desk:
    """仕事に使う、外とのやりとり。"""

    gate: Gate
    fetch: Callable[[str], str]
    # 件名と中身を、メールで知らせる
    alert: Callable[[str, str], None]
    today: date


def _migrate(desk: Desk, _: Event) -> Answer:
    return {"当てた変更": list(migrate(desk.gate.open()))}


def _usage(desk: Desk, _: Event) -> Answer:
    # 細かい桁まで出す。丸めて0にすると、ほとんど空なのか、読めていないのかを見分けられない
    used = desk.gate.used()
    return {
        place.value: {"DPU": round(x.dpu, 6), "MB": round(x.storage_bytes / 1e6, 6)}
        for place, x in used.items()
    }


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
    if desk.gate.here is not Place.PRODUCTION:
        message = "NPB公式を読みに行くのは本番だけ"
        raise PermissionError(message)
    # 2027年の1月は、日程のページそのものがなかった（404）。その年の試合のある月に寄せる
    month = min(max(desk.today.month, FIRST_MONTH), LAST_MONTH)
    return {"文字の数": len(desk.fetch(schedule_path(desk.today.replace(month=month, day=1))))}


JOBS: Mapping[str, Callable[[Desk, Event], Answer]] = {
    "migrate": _migrate,
    "usage": _usage,
    "switch": _switch,
    "probe": _probe,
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
