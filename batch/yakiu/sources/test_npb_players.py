# 仕様: PRC-materials, PRC-trouble
# 設計: DAT-careers
from datetime import date

import pytest

from tests.samples import player_html
from yakiu.domain.careers import Career, ClubYear
from yakiu.sources.npb_players import read_player
from yakiu.sources.page import PageError

DAY = date(2031, 4, 1)


def test_ドラフトと年ごとの球団だけを読む() -> None:
    html = player_html("2020年ドラフト2位", (2022, "読 売"), (2021, "横浜ＤｅＮＡ"))
    assert read_player(html, "7", DAY) == Career(
        "7", "2020年ドラフト2位", (ClubYear(2021, "横浜DeNA"), ClubYear(2022, "読売")), DAY
    )


def test_ドラフトも1軍の成績もない選手は空で読む() -> None:
    assert read_player(player_html(""), "7", DAY) == Career("7", "", (), DAY)


@pytest.mark.parametrize(
    ("before", "after", "why"),
    [
        ("pc_bio", "bio", "pc_bio"),
        ("ドラフト</th>", "指名</th>", "ドラフトの行がない"),
        ('<td class="year">2022', '<td class="year">昨年', "年度が数字ではない"),
        ('class="team">読 売', 'class="team">', "球団のない行"),
    ],
)
def test_ページの形が見本と違えば失敗する(before: str, after: str, why: str) -> None:
    html = player_html("2020年ドラフト2位", (2022, "読 売"))
    assert before in html
    with pytest.raises(PageError, match=why):
        read_player(html.replace(before, after), "7", DAY)
