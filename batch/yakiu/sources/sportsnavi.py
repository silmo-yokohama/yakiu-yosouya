# 仕様: PRC-pitches
# 設計: ARC-services
"""スポーツナビの、1球ごとの記録を読む。使うのは球種と球速だけ。"""

import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from yakiu.domain.game import GameKey, Side
from yakiu.domain.pitches import Pitch, Spot
from yakiu.domain.teams import SHORT_NAMES
from yakiu.sources.page import Node, PageError, number, parse

SPORTSNAVI_HOST = "baseball.yahoo.co.jp"
# 材料として AI に渡す言葉なので、知っている球種だけを通す
PITCH_KINDS = frozenset(
    {
        *("ストレート", "ツーシーム", "シュート", "カットボール", "スライダー", "スイーパー"),
        *("縦スライダー", "高速スライダー", "カーブ", "ナックルカーブ", "スローカーブ"),
        *("パワーカーブ", "フォーク", "スプリット", "チェンジアップ", "シンカー", "スクリュー"),
        *("パーム", "ナックル", "スローボール"),
    }
)
_GAME = re.compile(r"/npb/game/([0-9]+)/")
_SPEED = re.compile(r"([0-9]{2,3})km/h")
_KIND, _SPEED_HEAD, _NUMBER = "球種", "球速", "投球数"
_HALVES = {Side.VISITOR: 1, Side.HOME: 2}

type Pair = frozenset[str]


@dataclass(frozen=True, slots=True)
class AtBat:
    """打席のページから読んだもの。名前は、NPB公式の打席と同じかを確かめるために使う。"""

    batter: str
    pitcher: str
    pitches: tuple[Pitch, ...]


def day_path(day: date) -> str:
    return f"/npb/schedule/?date={day.isoformat()}"


def at_bat_path(number_of_game: str, spot: Spot) -> str:
    """打席のページ。最後の2桁は、その打席の途中を指すもので、いつも0にする。"""
    play = spot.play
    index = f"{play.inning:02}{_HALVES[play.side]}{spot.order:02}00"
    return f"/npb/game/{number_of_game}/score?index={index}"


def pair_of(key: GameKey) -> Pair:
    return frozenset((key.home, key.visitor))


def read_games(html: str) -> Mapping[Pair, str]:
    """1日の日程から、対戦する2球団と試合の番号を取る。

    同じ2球団の試合が2つある日は、どちらか決められないので、その試合だけを外す。
    """
    numbers: dict[str, Pair] = {}
    for link in parse(html).find_all("a"):
        found = _GAME.search(link.attrs.get("href", ""))
        words = {x for node in (link, *link.walk()) for x in node.children if isinstance(x, str)}
        names = {x.strip() for x in words}
        pair = frozenset(team for team, name in SHORT_NAMES.items() if name in names)
        if found and len(pair) == len(_HALVES):
            numbers[found[1]] = pair
    if not numbers:
        message = "日程から試合を1つも読めない"
        raise PageError(message)
    times = Counter(numbers.values())
    return {pair: no for no, pair in numbers.items() if times[pair] == 1}


def read_at_bat(html: str) -> AtBat:
    page = parse(html)
    return AtBat(_name(page, "batter"), _name(page, "pitcher"), _pitches(page))


def _name(page: Node, prefix: str) -> str:
    """打者か投手の名前。番号のつく要素は、利き腕で名前の終わりが変わる。"""
    names = {
        link.tight()
        for node in page.find_all()
        if node.attrs.get("id", "").startswith(prefix)
        for link in node.find_all("a")
        if link.tight()
    }
    if len(names) != 1:
        message = f"{prefix} の名前が1つに決まらない"
        raise PageError(message)
    return names.pop()


def _pitches(page: Node) -> tuple[Pitch, ...]:
    tables = [
        rows
        for table in page.find_all("table")
        if (rows := table.find_all("tr"))
        and {_KIND, _SPEED_HEAD} <= {x.tight() for x in rows[0].cells()}
    ]
    if len(tables) != 1:
        message = f"1球ごとの表が1つのはずが{len(tables)}個ある"
        raise PageError(message)
    head, *rows = tables[0]
    names = [x.tight() for x in head.cells()]
    found = []
    for count, row in enumerate(rows, 1):
        cells = dict(zip(names, (x.tight() for x in row.cells()), strict=False))
        if number(cells.get(_NUMBER, ""), _NUMBER) != count:
            message = "1球ごとの表に抜けがある"
            raise PageError(message)
        found.append(Pitch(_kind(cells.get(_KIND, "")), _speed(cells.get(_SPEED_HEAD, ""))))
    if not found:
        message = "1球も読めない"
        raise PageError(message)
    return tuple(found)


def _kind(text: str) -> str:
    return text if text in PITCH_KINDS else ""


def _speed(text: str) -> int | None:
    found = _SPEED.fullmatch(text)
    return int(found[1]) if found else None
