# 仕様: PRC-budget
# 設計: DAT-spending, ARC-guards
from datetime import date

import pytest

from tests.samples import MemoryDatabase
from yakiu.domain.spend import DOLLAR, MAIN_MODEL, Call, Level, Tokens
from yakiu.domain.usage import Place
from yakiu.store.spending import book_for, spent_in_month


def _call(entry: str, dollars: int) -> Call:
    return Call(entry, "予想", MAIN_MODEL, Tokens(1, 2, 3, 4), dollars * DOLLAR)


def _spend(database: MemoryDatabase, day: date, dollars: int, entry: str = "") -> None:
    call = _call(entry or day.isoformat(), dollars)
    book_for(database, Place.PRODUCTION, day).record(call)


def test_同じ呼び出しは残し直すと入れ替わる() -> None:
    database = MemoryDatabase()
    _spend(database, date(2031, 5, 3), 9, "a")
    _spend(database, date(2031, 5, 3), 2, "a")
    assert spent_in_month(database, date(2031, 5, 3)).total == 2 * DOLLAR
    assert database.count("SELECT COUNT(*) FROM ai_usage") == 1


def test_月の始めから終わりまでだけを数え半分の日までを分ける() -> None:
    database = MemoryDatabase()
    for day, dollars in (
        (date(2031, 4, 30), 1),
        (date(2031, 5, 1), 2),
        (date(2031, 5, 15), 4),
        (date(2031, 5, 16), 8),
        (date(2031, 5, 31), 16),
        (date(2031, 6, 1), 32),
    ):
        _spend(database, day, dollars)
    spent = spent_in_month(database, date(2031, 5, 20))
    assert (spent.total, spent.first_half) == (30 * DOLLAR, 6 * DOLLAR)


@pytest.mark.parametrize(
    ("here", "day", "dollars", "level"),
    [
        (Place.PRODUCTION, date(2031, 5, 15), 50, Level.CAREFUL),
        (Place.PRODUCTION, date(2031, 5, 16), 50, Level.NORMAL),
        (Place.PRODUCTION, date(2031, 5, 16), 80, Level.LIGHT),
        (Place.PRODUCTION, date(2031, 5, 16), 90, Level.STOPPED),
        (Place.STAGING, date(2031, 5, 16), 10, Level.STOPPED),
    ],
)
def test_残した額から書き方が変わり次の月に戻る(
    here: Place, day: date, dollars: int, level: Level
) -> None:
    database = MemoryDatabase()
    _spend(database, day, dollars)
    assert book_for(database, here, day).level() is level
    assert book_for(database, here, date(2031, 6, 1)).level() is Level.NORMAL
