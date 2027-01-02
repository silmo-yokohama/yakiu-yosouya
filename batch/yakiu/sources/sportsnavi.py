# 仕様: PRC-pitches
# 設計: ARC-services
"""スポーツナビの、1球ごとの記録を読む。使うのは球種と球速だけ。"""

import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta

from yakiu.domain.game import GameKey, Side
from yakiu.domain.pitches import Pitch, Spot
from yakiu.domain.teams import SHORT_NAMES
from yakiu.sources.page import Node, PageError, number, parse

SPORTSNAVI_HOST = "baseball.yahoo.co.jp"
# ないページを開いたときの転送先
NOT_FOUND_PAGE = "https://sports.yahoo.co.jp/error/notfound"
DAYS_IN_WEEK = 7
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
_NAME_CLASSES = ("bb-scheduleTable__homeName", "bb-scheduleTable__awayName")
_BATTER, _PITCHER = "打者", "投手"
_KIND, _SPEED_HEAD, _NUMBER, _RESULT = "球種", "球速", "投球数", "結果"
# 打席が続いている球の結果
_GOING_ON = frozenset({"ボール", "見逃し", "空振り", "ファウル"})
_HALVES = {Side.VISITOR: 1, Side.HOME: 2}

type Pair = frozenset[str]


@dataclass(frozen=True, slots=True)
class AtBat:
    """打席のページから読んだもの。名前は、NPB公式の打席と同じかを確かめるために使う。"""

    batter: str
    pitcher: str
    pitches: tuple[Pitch, ...]
    # 最後の球で、打席が終わっているか。途中で盗塁などがあると、そこまでのページかもしれない
    finished: bool


def week_of(day: date) -> tuple[date, ...]:
    """月曜から日曜まで。日程の1ページぶん。"""
    monday = day - timedelta(days=day.weekday())
    return tuple(monday + timedelta(days=x) for x in range(DAYS_IN_WEEK))


def week_path(day: date) -> str:
    """day の入る週の日程。1ページに1週間ぶんあるので、いつも月曜の住所で読み、枚数を減らす。"""
    return f"/npb/schedule/?date={week_of(day)[0].isoformat()}"


def at_bat_path(number_of_game: str, spot: Spot) -> str:
    """打席のページ。最後の2桁は、その打席の途中を指すもので、いつも0にする。"""
    play = spot.play
    index = f"{play.inning:02}{_HALVES[play.side]}{spot.order:02}00"
    return f"/npb/game/{number_of_game}/score?index={index}"


def pair_of(key: GameKey) -> Pair:
    return frozenset((key.home, key.visitor))


def read_week(html: str, day: date) -> Mapping[date, Mapping[Pair, str]]:
    """day の入る週の日程から、日ごとに、対戦する2球団と試合の番号を取る。

    同じ2球団の試合が2つある日は、どちらか決められないので、その試合だけを外す。
    """
    names = {f"{x.month}月{x.day}日": x for x in week_of(day)}
    week: dict[date, Mapping[Pair, str]] = {}
    for body in parse(html).one("table", id_="wk_sche").find_all("tbody"):
        heads = [x.tight().split("（")[0] for x in body.find_all("th")]
        if len(heads) != 1 or heads[0] not in names:
            message = "日程の日付が、決めた形と違う"
            raise PageError(message)
        week[names[heads[0]]] = _games_of(body)
    if len(week) != len(names):
        message = "日程が1週間ぶんない"
        raise PageError(message)
    return week


def _games_of(body: Node) -> Mapping[Pair, str]:
    found: list[tuple[Pair, str]] = []
    for row in body.find_all("tr"):
        teams = {x.tight() for side in _NAME_CLASSES for x in row.find_all(class_=side)}
        pair = frozenset(team for team, name in SHORT_NAMES.items() if name in teams)
        links = (_GAME.search(x.attrs.get("href", "")) for x in row.find_all("a"))
        numbers = {x[1] for x in links if x}
        # 球団の対抗戦ではない試合と、番号の付いていない試合は読まない
        if len(pair) == len(_HALVES) and len(numbers) == 1:
            found.append((pair, numbers.pop()))
    times = Counter(pair for pair, _ in found)
    return {pair: no for pair, no in found if times[pair] == 1}


def read_at_bat(html: str) -> AtBat:
    page = parse(html)
    rows = page.one("table", id_="gm_rslt").find_all("tr")
    if len(rows) != len((_BATTER, _PITCHER)):
        message = "投手と打者の表の形が違う"
        raise PageError(message)
    people = _by_head(*rows)
    if not (people.get(_BATTER) and people.get(_PITCHER)):
        message = "投手か打者の名前がない"
        raise PageError(message)
    return AtBat(people[_BATTER], people[_PITCHER], *_pitches(page))


def _by_head(head: Node, row: Node) -> Mapping[str, str]:
    """見出しごとの、すぐ下のますの字。見出しが2つのますにまたがるときは、左のます。"""
    texts = [x.tight() for x in row.cells()]
    found: dict[str, str] = {}
    at = 0
    for cell in head.cells():
        if at < len(texts):
            found[cell.tight()] = texts[at]
        at += number(cell.attrs.get("colspan", "1"), "ますの幅")
    return found


def _pitches(page: Node) -> tuple[tuple[Pitch, ...], bool]:
    """1球ごとの球種と球速と、最後の球で打席が終わったか。"""
    tables = [
        rows
        for table in page.find_all("table")
        if (rows := table.find_all("tr"))
        and {_KIND, _SPEED_HEAD, _RESULT} <= {x.tight() for x in rows[0].cells()}
    ]
    if len(tables) != 1:
        message = f"1球ごとの表が1つのはずが{len(tables)}個ある"
        raise PageError(message)
    head, *rows = tables[0]
    found = []
    last = ""
    for count, row in enumerate(rows, 1):
        # 「投球数」の左のますが、その打席の何球目か。右は、その投手の通算
        cells = _by_head(head, row)
        if number(cells.get(_NUMBER, ""), _NUMBER) != count:
            message = "1球ごとの表に抜けがある"
            raise PageError(message)
        last = cells.get(_RESULT, "")
        found.append(Pitch(_kind(cells.get(_KIND, "")), _speed(cells.get(_SPEED_HEAD, ""))))
    if not found:
        message = "1球も読めない"
        raise PageError(message)
    return tuple(found), last not in _GOING_ON


def _kind(text: str) -> str:
    return text if text in PITCH_KINDS else ""


def _speed(text: str) -> int | None:
    found = _SPEED.fullmatch(text)
    return int(found[1]) if found else None
