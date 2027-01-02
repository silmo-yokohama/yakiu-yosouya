# 仕様: PRC-backfill, PRC-materials
# 設計: DAT-duels
from dataclasses import replace

from tests.samples import MemoryDatabase
from yakiu.domain.duels import PitcherYear
from yakiu.store.duels import load_years, save_years

YEARS = (
    PitcherYear(2031, "db", "架空 一郎", None),
    PitcherYear(2031, "db", "架空 二郎", {}),
    PitcherYear(2031, "db", "架空 三郎", {"c": (2, 1), "t": (0, 1)}),
)


def test_勝ち負けのない年と分からない年を分けたまま読み戻す() -> None:
    database = MemoryDatabase()
    save_years(database, YEARS)
    assert {x.name: x for x in load_years(database)} == {x.name: x for x in YEARS}


def test_同じ投手の同じ年は新しい方になる() -> None:
    database = MemoryDatabase()
    save_years(database, YEARS[:1])
    fixed = replace(YEARS[0], duels={"c": (1, 0)})
    save_years(database, [fixed])
    assert load_years(database) == (fixed,)
