# 仕様: PRC-materials
# 設計: DAT-careers
from dataclasses import replace
from datetime import date

from tests.samples import MemoryDatabase
from yakiu.domain.careers import Career, ClubYear
from yakiu.store.careers import load_careers, save_career

DAY = date(2031, 4, 1)
CAREER = Career(
    "7", "2020年ドラフト2位", (ClubYear(2021, "千葉ロッテ"), ClubYear(2022, "読売")), DAY
)


def test_書いたとおりに読み戻し読み直すと新しい方になる() -> None:
    database = MemoryDatabase()
    assert load_careers(database) == {}
    unread = Career("8", "", (), DAY, readable=False)
    save_career(database, CAREER)
    save_career(database, unread)
    assert load_careers(database) == {"7": CAREER, "8": unread}
    fixed = replace(
        CAREER, draft="2020年ドラフト1位", years=CAREER.years[1:], read_on=date(2032, 4, 1)
    )
    save_career(database, fixed)
    assert load_careers(database)["7"] == fixed
