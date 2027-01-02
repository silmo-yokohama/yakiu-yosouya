# 仕様: PRC-pitches
# 設計: ARC-services
import pytest

from tests.samples import DAY, navi_at_bat_html, navi_day_html
from yakiu.domain.game import Kind, PlateAppearance, Side
from yakiu.domain.pitches import Pitch, Spot
from yakiu.sources.page import PageError
from yakiu.sources.sportsnavi import AtBat, at_bat_path, day_path, read_at_bat, read_games

PITCHES = (("ストレート", "150km/h"), ("フォーク", "138km/h"))


def test_日程から2球団で試合の番号を引く() -> None:
    html = navi_day_html((101, "DeNA", "広島"), (102, "巨人", "阪神"))
    assert read_games(html) == {
        frozenset({"db", "c"}): "101",
        frozenset({"g", "t"}): "102",
    }


def test_同じ2球団が2試合ある日はその試合だけを外す() -> None:
    html = navi_day_html((101, "DeNA", "広島"), (102, "巨人", "阪神"), (103, "DeNA", "広島"))
    assert read_games(html) == {frozenset({"g", "t"}): "102"}


def test_試合が1つも読めない日程は形が違うと見る() -> None:
    with pytest.raises(PageError):
        read_games("<p>架空の見本</p>")


@pytest.mark.parametrize(
    ("side", "inning", "order", "index"),
    [(Side.VISITOR, 1, 1, "0110100"), (Side.HOME, 10, 12, "1021200")],
)
def test_回と表裏と何人目かで打席の住所を作る(
    side: Side, inning: int, order: int, index: str
) -> None:
    play = PlateAppearance(side, 1, inning, 1, "1", "2", Kind.SINGLE, "", 0)
    assert at_bat_path("101", Spot(play, order)) == f"/npb/game/101/score?index={index}"
    assert day_path(DAY) == "/npb/schedule/?date=2031-05-03"


def test_打者と投手と球種と球速を読む() -> None:
    found = read_at_bat(navi_at_bat_html("見本 太郎", "見本 投手", *PITCHES))
    assert found == AtBat(
        "見本太郎", "見本投手", (Pitch("ストレート", 150), Pitch("フォーク", 138))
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
