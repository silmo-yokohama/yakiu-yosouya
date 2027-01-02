# 仕様: PRC-backfill, PRC-materials
# 設計: DAT-past
from dataclasses import replace
from datetime import date

from tests.samples import MemoryDatabase
from yakiu.domain.duels import Ledger, PastGame, PitcherYear
from yakiu.store.duels import load_ledger, save_season

GAME = PastGame("g1", date(2031, 5, 3), "db", "c", "見本球場", 2, 1, "見本 太郎", "架空 一郎")
DRAW = PastGame("g2", date(2031, 5, 4), "c", "db", "別の球場", 1, 1)
YEAR = PitcherYear(2031, "db", "見本 太郎", sure=False)
LEDGER = Ledger((GAME, DRAW), (YEAR,))


def test_書いたとおりに読み戻す() -> None:
    database = MemoryDatabase()
    assert load_ledger(database) == Ledger()
    save_season(database, LEDGER)
    assert load_ledger(database) == LEDGER


def test_数え直すと新しい方になる() -> None:
    database = MemoryDatabase()
    save_season(database, LEDGER)
    fixed = Ledger((replace(GAME, winner="見本 次郎"), DRAW), (replace(YEAR, sure=True),))
    save_season(database, fixed)
    assert load_ledger(database) == fixed
