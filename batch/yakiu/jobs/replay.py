# 仕様: PRC-replay
# 設計: DAT-games, DAT-starters, DAT-moves
"""過去の日を指定して、その朝に分かっていた記録だけをそろえる。取得元のページは読まない。"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from yakiu.domain.checks import problems
from yakiu.domain.game import DayPlan, GameRecord, RosterMove, Side, Starter
from yakiu.store.database import Database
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
    actual = {game.key.game_id: _actual_starters(game) for game in results}
    plans = tuple(
        # 昨季の予告先発は残っていないので、実際に先発した投手を予告の代わりにする
        plan if plan.starters else DayPlan(plan.key, plan.place, actual.get(plan.key.game_id, ()))
        for plan in morning.plans
    )
    found = {game.key.game_id: problems(game) for game in results}
    return Replay(
        morning=Morning(day, plans, morning.past, morning.moves),
        results=results,
        problems={game_id: reasons for game_id, reasons in found.items() if reasons},
    )


def _actual_starters(game: GameRecord) -> tuple[Starter, ...]:
    return tuple(
        Starter(game.key.game_id, side, line.name, line.player_id)
        for side in Side
        for line in game.pitching
        if line.side is side and line.line_no == 1
    )
