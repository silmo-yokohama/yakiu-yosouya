# 仕様: PRC-backfill, PRC-materials
# 設計: DAT-awards
from dataclasses import replace

from tests.samples import MemoryDatabase
from yakiu.domain.awards import Award
from yakiu.store.awards import load_awards, save_awards

AWARD = Award(2031, "7", "首位打者賞", "初受賞")


def test_書いたとおりに読み戻し読み直すと新しい方になる() -> None:
    database = MemoryDatabase()
    assert load_awards(database) == ()
    save_awards(database, [AWARD])
    assert load_awards(database) == (AWARD,)
    fixed = replace(AWARD, details="2度目")
    save_awards(database, [fixed])
    assert load_awards(database) == (fixed,)
