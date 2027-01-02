# 仕様: PRC-pitches
# 設計: DAT-pages
"""1球ごとの記録の形と、どの打席を読みに行くか。計算と答え合わせには使わない。"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from yakiu.domain.game import OUTS_PER_INNING, GameRecord, Kind, PlateAppearance
from yakiu.domain.moments import deciding_play, halves_of, player_names

# 三振に要る、いちばん少ない球数（PRC-pitches）
LEAST_TO_STRIKE_OUT = 3
# 四球になるボールの数（PRC-pitches）
BALLS_TO_WALK = 4
# 取得元によって使い分けの違う、同じ字
_SAME_LETTERS = str.maketrans("髙﨑", "高崎")


@dataclass(frozen=True, slots=True)
class Pitch:
    """1球。kind は球種、speed は時速（km）。取得元に出ていなければ空。"""

    kind: str
    speed: int | None


@dataclass(frozen=True, slots=True)
class AtBat:
    """取得元が出している1打席。名前は、NPB公式の打席と同じかを確かめるために使う。"""

    batter: str
    pitcher: str
    pitches: tuple[Pitch, ...]
    # ボールの数
    balls: int
    # 最後の球の結果が、ボールや空振りではなく、打席の終わりを表しているか
    ended: bool


@dataclass(frozen=True, slots=True)
class Spot:
    """打席の場所。order は、その回の何人目か。"""

    play: PlateAppearance
    order: int


class Scene(StrEnum):
    """読みに行く場面の種類。"""

    DECIDING = "deciding"
    # 1人の投手が、打者3人を全員三振にした回
    STRUCK_OUT = "struck_out"


@dataclass(frozen=True, slots=True)
class Group:
    """1つの場面の、読む順に並べた打席。"""

    scene: Scene
    spots: tuple[Spot, ...]


def spots_to_read(game: GameRecord) -> tuple[Group, ...]:
    """読みに行く打席を、大事な順に。1つの場面は、先頭から読み、要らないと分かったら途中でやめる。

    NPB公式の記録で場面を選んでから読むのは、読むページを減らすため。
    """
    halves = halves_of(game)
    deciding = deciding_play(game)
    found: list[Group] = []
    # 申告敬遠には、投げた球がない
    if deciding and deciding.kind is not Kind.INTENTIONAL_WALK:
        order = halves[(deciding.side, deciding.inning)].index(deciding) + 1
        found.append(Group(Scene.DECIDING, (Spot(deciding, order),)))
    found += [
        Group(Scene.STRUCK_OUT, tuple(Spot(x, order) for order, x in enumerate(plays, 1)))
        for plays in halves.values()
        if _all_struck_out(plays)
    ]
    return tuple(found)


def _all_struck_out(plays: Sequence[PlateAppearance]) -> bool:
    """1人の投手が、打者3人を全員三振にした回か。イマキュレートイニングになりうるのは、この回だけ。"""
    return (
        len(plays) == OUTS_PER_INNING
        and all(x.kind is Kind.STRIKEOUT for x in plays)
        and len({x.pitcher_id for x in plays}) == 1
    )


def worth_going_on(scene: Scene, pitches: Sequence[Pitch]) -> bool:
    """この打席を読んだあとも、場面の続きを読むか。4球以上なら、もうイマキュレートイニングではない。"""
    return scene is Scene.STRUCK_OUT and len(pitches) == LEAST_TO_STRIKE_OUT


def same_name(known: str, shown: str) -> bool:
    """NPB公式の名前と、ほかの取得元の名前が同じ人か。

    NPB公式の成績の表は名字だけのことがあるので、頭が合えばよいとする。
    """
    short, full = ("".join(x.split()).translate(_SAME_LETTERS) for x in (known, shown))
    return bool(short) and full.startswith(short)


def agrees(found: AtBat, game: GameRecord, spot: Spot) -> bool:
    """NPB公式の打席と同じ打者と投手で、最後の球まであるか。違えば使わない。"""
    names = player_names(game)
    play = spot.play
    return (
        same_name(names.get(play.batter_id, ""), found.batter)
        and same_name(names.get(play.pitcher_id, ""), found.pitcher)
        and _is_whole(found, play.kind)
    )


def _is_whole(found: AtBat, kind: Kind) -> bool:
    """打席の途中までのページではないか。途中で盗塁などがあると、そこで切れているかもしれない。"""
    if kind is Kind.WALK:
        return found.balls == BALLS_TO_WALK
    enough = kind is not Kind.STRIKEOUT or len(found.pitches) >= LEAST_TO_STRIKE_OUT
    return found.ended and enough
