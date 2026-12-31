# 仕様: PRC-materials, PRC-trouble
# 設計: DAT-starters
from collections.abc import Sequence

import pytest

from tests.samples import DAY, HOME, TEAMS, starter_unit, starters_html
from yakiu.domain.game import GameKey, ScheduledGame, Side, Starter, Status
from yakiu.sources.npb_starters import read_starters
from yakiu.sources.page import PageError

GAMES = [ScheduledGame(GameKey(DAY, "kmm", "ymn", n), "", "", Status.SCHEDULED) for n in (4, 5)]


def read(html: str, games: Sequence[ScheduledGame] = GAMES[:1]) -> tuple[Starter, ...]:
    return read_starters(html, DAY, games, teams=TEAMS)


def test_両チームの先発を読む() -> None:
    found = read(starters_html(DAY, starter_unit("見本 太郎", "見本 次郎")))
    assert found == (
        Starter("2031-05-03-kmm-ymn-04", Side.HOME, "見本 太郎"),
        Starter("2031-05-03-kmm-ymn-04", Side.VISITOR, "見本 次郎"),
    )


@pytest.mark.parametrize("name", ["", "未定", "未発表"])
def test_まだ出ていない先発は入れない(name: str) -> None:
    found = read(starters_html(DAY, starter_unit("見本 太郎", name)))
    assert [x.side for x in found] == [Side.HOME]


def test_選手の番号があれば読む() -> None:
    unit = starter_unit("甲", "乙", player="/bis/players/7.html")
    assert [x.player_id for x in read(starters_html(DAY, unit))] == ["7", None]


def test_選手のリンクの形が違えば失敗する() -> None:
    with pytest.raises(PageError):
        read(starters_html(DAY, starter_unit("甲", "乙", player="/players/7")))


def test_ダブルヘッダーは回戦で見分ける() -> None:
    html = starters_html(DAY, starter_unit("甲", "乙", 5), starter_unit("丙", "丁", 4))
    assert [(x.game_id[-2:], x.name) for x in read(html, GAMES)] == [
        ("05", "甲"),
        ("05", "乙"),
        ("04", "丙"),
        ("04", "丁"),
    ]


def test_試合のない日は空になる() -> None:
    assert read(starters_html(DAY), []) == ()


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("5月3日", "5月2日"),
        (HOME, "知らない球団"),
        ("team_left", "team_x"),
        ('class="unit"', 'class="box"'),
        ("<span>", "<b>"),
    ],
)
def test_ページの形が見本と違えば失敗する(before: str, after: str) -> None:
    html = starters_html(DAY, starter_unit("甲", "乙"))
    assert before in html
    with pytest.raises(PageError):
        read(html.replace(before, after))


def test_試合があるのに中身がなければ失敗する() -> None:
    with pytest.raises(PageError):
        read(starters_html(DAY))


def test_同じ試合の先発が2つあれば失敗する() -> None:
    unit = starter_unit("甲", "乙")
    with pytest.raises(PageError, match="2つ"):
        read(starters_html(DAY, unit, unit))
