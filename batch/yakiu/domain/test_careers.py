# 仕様: PRC-materials
# 設計: DAT-careers
from dataclasses import replace
from datetime import date

import pytest

from yakiu.domain.careers import Career, ClubYear, years_at

CAREER = Career(
    "1",
    "",
    (
        *(ClubYear(x, "東北楽天") for x in (2021, 2022, 2023, 2025)),
        ClubYear(2026, "読売"),
        ClubYear(2031, "読売"),
    ),
    date(2031, 4, 1),
)


def test_古巣にいた年を続いた年でまとめる() -> None:
    assert years_at(CAREER, "e", 2031) == "2021年から2023年まで、2025年"


def test_その試合の年より前だけを見る() -> None:
    assert years_at(CAREER, "g", 2031) == "2026年"
    assert years_at(CAREER, "g", 2026) is None


def test_いたことのない球団は空() -> None:
    assert years_at(CAREER, "t", 2031) is None


def test_読んだあとの年は終わりの年を書かない() -> None:
    early = replace(CAREER, years=CAREER.years[:-1], read_on=date(2027, 4, 1))
    assert years_at(early, "g", 2027) == "2026年"
    assert years_at(early, "g", 2029) == "2026年から"
    # 読む前に離れた球団は、あとの年でも変わらない
    assert years_at(early, "e", 2029) == "2021年から2023年まで、2025年"


@pytest.mark.parametrize(
    ("read_year", "years"),
    [
        # 読む年に、もう移っていた
        (2027, (ClubYear(2026, "読売"), ClubYear(2027, "東北楽天"))),
        # 読む前の年の途中で移った。どちらが先か分からない
        (2027, (ClubYear(2026, "読売"), ClubYear(2026, "東北楽天"))),
        # 読む年も、その前の年も、1軍の成績がない
        (2029, (ClubYear(2026, "読売"),)),
    ],
)
def test_読んだときにいたと分からない球団は終わりの年を書く(
    read_year: int, years: tuple[ClubYear, ...]
) -> None:
    career = Career("1", "", years, date(read_year, 7, 1))
    assert years_at(career, "g", 2031) == "2026年"
