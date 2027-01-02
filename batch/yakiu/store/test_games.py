# 仕様: PRC-results, PRC-replay
# 設計: DAT-games, DAT-batting, DAT-plays, DAT-pitching
from collections.abc import Sequence
from dataclasses import replace
from datetime import timedelta

import pytest

from tests.samples import DAY, TEAMS, MemoryDatabase, home_win
from yakiu.domain.game import Competition, GameRecord, Outing, ScheduledGame, Side, Status
from yakiu.sources.npb_box import read_box
from yakiu.store.database import Cursor, Value
from yakiu.store.games import (
    FinalScore,
    final_scores,
    finished_between,
    games_on,
    last_day,
    outings_in,
    save_game,
    save_schedule,
    unsettled,
)

GAME = read_box(home_win(), ended_on=DAY, teams=TEAMS)
ROW = ScheduledGame(GAME.key, "見本", "14:00", Status.SCHEDULED)
NEXT = DAY + timedelta(days=1)


class BrokenCursor:
    """投手成績を書くところで失敗する。"""

    def __init__(self, cursor: Cursor) -> None:
        self._cursor = cursor

    def execute(self, query: str, params: Sequence[Value] = (), /) -> object:
        return self._cursor.execute(query, params)

    def executemany(self, query: str, params: Sequence[Sequence[Value]], /) -> object:
        if "pitching_lines" in query:
            raise ConnectionError
        return self._cursor.executemany(query, params)

    def fetchall(self) -> Sequence[Sequence[Value]]:
        return self._cursor.fetchall()


class BrokenDatabase(MemoryDatabase):
    broken = False

    def cursor(self) -> Cursor:
        cursor = super().cursor()
        return BrokenCursor(cursor) if self.broken else cursor


def test_途中で失敗したら前の記録がそのまま残る() -> None:
    database = BrokenDatabase()
    save_game(database, GAME)
    database.broken = True
    with pytest.raises(ConnectionError):
        save_game(database, replace(GAME, place="別の見本"))
    database.broken = False
    assert finished_between(database, DAY, NEXT) == (GAME,)


def test_日程の取り直しは結果のある試合を変えない() -> None:
    database = MemoryDatabase()
    save_schedule(database, [ROW])
    save_schedule(database, [replace(ROW, place="移した球場")])
    assert games_on(database, DAY) == ((GAME.key, "移した球場"),)
    save_game(database, GAME)
    save_schedule(database, [replace(ROW, place="別の見本")])
    assert games_on(database, DAY) == ((GAME.key, GAME.place),)
    assert finished_between(database, DAY, NEXT) == (GAME,)


def test_終わった日の範囲は最後の日を含まない() -> None:
    database = MemoryDatabase()
    save_game(database, GAME)
    assert finished_between(database, DAY - timedelta(days=1), DAY) == ()
    assert finished_between(database, NEXT, NEXT + timedelta(days=1)) == ()
    assert finished_between(database, DAY, NEXT) == (GAME,)


def test_取り終えていない試合だけを返す() -> None:
    database = MemoryDatabase()
    save_schedule(database, [ROW])
    assert unsettled(database, DAY - timedelta(days=1)) == {}
    assert unsettled(database, DAY) == {GAME.key: Status.SCHEDULED}
    save_game(database, GameRecord(GAME.key, GAME.competition, GAME.place, Status.SUSPENDED))
    assert unsettled(database, DAY) == {GAME.key: Status.SUSPENDED}
    save_game(database, GAME)
    assert unsettled(database, DAY) == {}


def test_日程を取ってある最後の日はその日を含む() -> None:
    database = MemoryDatabase()
    assert last_day(database, DAY) is None
    save_schedule(database, [ROW])
    assert last_day(database, DAY - timedelta(days=1)) is None
    assert last_day(database, DAY) == DAY
    assert last_day(database, NEXT) == DAY


def test_記録を残し終えたその年の試合だけの得点を返す() -> None:
    database = MemoryDatabase()
    save_schedule(database, [ROW])
    assert final_scores(database, DAY.year) == {}
    save_game(database, GAME)
    assert final_scores(database, DAY.year) == {
        GAME.key.game_id: FinalScore(Competition.REGULAR, home_runs=1, visitor_runs=0)
    }
    assert final_scores(database, DAY.year - 1) == {}


def test_その年に投手が投げた公式戦だけを読む() -> None:
    database = MemoryDatabase()
    save_game(database, GAME)
    climax = replace(GAME.key, game_date=NEXT, round_no=GAME.key.round_no + 1)
    save_game(database, replace(GAME, key=climax, competition=Competition.CLIMAX))
    inter = replace(GAME.key, game_date=DAY - timedelta(days=1), round_no=GAME.key.round_no - 1)
    save_game(
        database,
        replace(GAME, key=inter, ended_on=inter.game_date, competition=Competition.INTERLEAGUE),
    )
    later = DAY + timedelta(days=9)
    rivals = {Side.VISITOR: GAME.key.home, Side.HOME: GAME.key.visitor}
    found = outings_in(database, DAY.year, later)
    # 公式戦と交流戦の2試合分
    assert len(found) == 2 * len(GAME.pitching)
    assert set(found) == {Outing(DAY.year, rivals[x.side], x) for x in GAME.pitching}
    # その日に終わった試合は、その日の朝にはまだ使わない
    assert len(outings_in(database, DAY.year, DAY)) == len(GAME.pitching)
    assert outings_in(database, DAY.year - 1, later) == ()
