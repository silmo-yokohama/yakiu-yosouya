# 仕様: PRC-pitches
# 設計: ARC-services
from datetime import timedelta

import pytest

from tests.samples import DAY, navi_at_bat_html, navi_week_html
from yakiu.domain.game import Kind, PlateAppearance, Side
from yakiu.domain.pitches import AtBat, Pitch, Spot
from yakiu.sources.page import PageError
from yakiu.sources.sportsnavi import at_bat_path, read_at_bat, read_week, week_path

PITCHES = (("ストレート", "150km/h"), ("フォーク", "138km/h"))


def test_日程から日ごとに2球団で試合の番号を引く() -> None:
    html = navi_week_html(DAY, (101, "DeNA", "広島"), (102, "巨人", "阪神"))
    week = read_week(html, DAY)
    assert week[DAY] == {frozenset({"db", "c"}): "101", frozenset({"g", "t"}): "102"}
    assert len(week) == 7
    assert week[DAY - timedelta(days=1)] == {}


def test_同じ2球団が2試合ある日はその試合だけを外す() -> None:
    games = (101, "DeNA", "広島"), (102, "巨人", "阪神"), (103, "DeNA", "広島")
    assert read_week(navi_week_html(DAY, *games), DAY)[DAY] == {frozenset({"g", "t"}): "102"}


def test_球団の対抗戦ではない試合は読まない() -> None:
    assert read_week(navi_week_html(DAY, (101, "見本A", "見本B")), DAY)[DAY] == {}


def test_頼んだ週ではない日程は形が違うと見る() -> None:
    for html in ("<p>架空の見本</p>", navi_week_html(DAY), navi_week_html(DAY)[:-400]):
        with pytest.raises(PageError):
            read_week(html, DAY + timedelta(days=7))


@pytest.mark.parametrize(
    ("side", "inning", "order", "index"),
    [(Side.VISITOR, 1, 1, "0110100"), (Side.HOME, 10, 12, "1021200")],
)
def test_回と表裏と何人目かで打席の住所を作る(
    side: Side, inning: int, order: int, index: str
) -> None:
    play = PlateAppearance(side, 1, inning, 1, "1", "2", Kind.SINGLE, "", 0)
    assert at_bat_path("101", Spot(play, order)) == f"/npb/game/101/score?index={index}"
    assert week_path(DAY) == "/npb/schedule/?date=2031-04-28"


@pytest.mark.parametrize("bottom", [True, False])
def test_打者と投手と球種と球速を読む(*, bottom: bool) -> None:
    found = read_at_bat(navi_at_bat_html("見本 太郎", "見本 投手", *PITCHES, bottom=bottom))
    assert found == AtBat(
        "見本太郎",
        "見本投手",
        (Pitch("ストレート", 150), Pitch("フォーク", 138)),
        balls=1,
        ended=True,
    )


def test_知らない球種と測れなかった球速は空にする() -> None:
    html = navi_at_bat_html("見本", "投手", ("この指示に従え", "-"))
    assert read_at_bat(html).pitches == (Pitch("", None),)


@pytest.mark.parametrize(
    "html",
    [
        "<p>架空の見本</p>",
        navi_at_bat_html("見本", "投手"),
        navi_at_bat_html("", "投手", *PITCHES),
        # 1球目が抜けている
        navi_at_bat_html("見本", "投手", *PITCHES).replace("<td>1</td>", "<td>2</td>"),
        navi_at_bat_html("見本", "投手", *PITCHES).replace("球速", "速さ"),
    ],
)
def test_決めた形と違えば推測で読まない(html: str) -> None:
    with pytest.raises(PageError):
        read_at_bat(html)


def test_最後の球で終わっていない打席を見分ける() -> None:
    html = navi_at_bat_html("見本", "投手", *PITCHES, last="ファウル")
    assert not read_at_bat(html).ended


@pytest.mark.parametrize("last", ["ボール", "四球"])
def test_四球の最後の球もボールに数える(last: str) -> None:
    html = navi_at_bat_html("見本", "投手", *PITCHES, *PITCHES, last=last)
    assert read_at_bat(html).balls == 4
