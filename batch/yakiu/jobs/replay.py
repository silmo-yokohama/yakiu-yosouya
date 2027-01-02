# 仕様: PRC-replay
# 設計: DAT-games, DAT-starters, DAT-moves
"""過去の日を指定して、その朝に分かっていた記録だけをそろえる。取得元のページは読まない。"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta

from yakiu.domain.awards import Award
from yakiu.domain.checks import problems
from yakiu.domain.duels import Ledger
from yakiu.domain.game import DayPlan, GameRecord, RosterMove
from yakiu.store.awards import load_awards
from yakiu.store.database import Database
from yakiu.store.duels import load_ledger
from yakiu.store.games import finished_between, games_on
from yakiu.store.notices import moves_between, starters_on


@dataclass(frozen=True, slots=True)
class Morning:
    """その日の朝の材料。計算には、これだけを渡す。"""

    day: date
    plans: tuple[DayPlan, ...]
    # 前の日までに終わった試合
    past: tuple[GameRecord, ...]
    # 前の日までの公示
    moves: tuple[RosterMove, ...]
    # 前の年までの試合の結果。この日の年より前の分だけを、話に使う
    ledger: Ledger = field(default_factory=Ledger)
    # 選手の表彰歴。同じく、この日の年より前の分だけを使う
    awards: tuple[Award, ...] = ()


def morning_of(database: Database, day: date, *, since: date) -> Morning:
    """since から day の前の日までの記録で、day の朝をそろえる。毎朝の回でも、同じものを使う。"""
    starters = starters_on(database, day)
    return Morning(
        day=day,
        plans=tuple(
            DayPlan(key, place, tuple(x for x in starters if x.game_id == key.game_id))
            for key, place in games_on(database, day)
        ),
        past=finished_between(database, since, day),
        moves=moves_between(database, since, day),
        ledger=load_ledger(database),
        awards=load_awards(database),
    )


@dataclass(frozen=True, slots=True)
class Replay:
    """動かし直した1日。"""

    morning: Morning
    # その日に終わった試合。予想を出したあとの採点にだけ使う
    results: tuple[GameRecord, ...]
    # 検算の合わない試合と、その理由
    problems: Mapping[str, Sequence[str]]


def replay(database: Database, day: date, *, since: date) -> Replay:
    """朝の材料と、その日の結果を分けて返す。"""
    results = finished_between(database, day, day + timedelta(days=1))
    morning = morning_of(database, day, since=since)
    actual = {game.key.game_id: game.starters() for game in results}
    plans = tuple(
        # 昨季の予告先発は残っていないので、実際に先発した投手を予告の代わりにする（PRC-replay）
        plan if plan.starters else DayPlan(plan.key, plan.place, actual.get(plan.key.game_id, ()))
        for plan in morning.plans
    )
    found = {game.key.game_id: problems(game) for game in results}
    return Replay(
        morning=replace(morning, plans=plans),
        results=results,
        problems={game_id: reasons for game_id, reasons in found.items() if reasons},
    )
