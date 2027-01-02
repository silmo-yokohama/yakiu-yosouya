# 仕様: PRC-pitches
# 設計: DAT-pages
"""1球ごとの記録の形と、どの打席を読みに行くか。計算と答え合わせには使わない。"""

from collections.abc import Sequence
from dataclasses import dataclass

from yakiu.domain.game import OUTS_PER_INNING, GameRecord, Kind, PlateAppearance
from yakiu.domain.moments import deciding_play, halves_of

# 三振に要る、いちばん少ない球数
LEAST_TO_STRIKE_OUT = 3
# 取得元によって使い分けの違う、同じ字
_SAME_LETTERS = str.maketrans("髙﨑", "高崎")


@dataclass(frozen=True, slots=True)
class Pitch:
    """1球。kind は球種、speed は時速（km）。取得元に出ていなければ空。"""

    kind: str
    speed: int | None


@dataclass(frozen=True, slots=True)
class Spot:
    """打席の場所。order は、その回の何人目か。"""

    play: PlateAppearance
    order: int


def spots_to_read(game: GameRecord) -> tuple[tuple[Spot, ...], ...]:
    """読みに行く打席を、大事な順に。1つの並びは、先頭から読み、要らないと分かったら途中でやめる。

    NPB公式の記録で場面を選んでから読むのは、読むページを減らすため。
    """
    halves = halves_of(game)
    deciding = deciding_play(game)
    found: list[tuple[Spot, ...]] = []
    if deciding:
        order = halves[(deciding.side, deciding.inning)].index(deciding) + 1
        found.append((Spot(deciding, order),))
    found += [
        tuple(Spot(x, order) for order, x in enumerate(plays, 1))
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


def worth_going_on(spots: Sequence[Spot], pitches: Sequence[Pitch]) -> bool:
    """この打席を読んだあとも、並びの続きを読むか。4球以上なら、もうイマキュレートイニングではない。"""
    return len(spots) > 1 and len(pitches) == LEAST_TO_STRIKE_OUT


def same_name(known: str, shown: str) -> bool:
    """NPB公式の名前と、ほかの取得元の名前が同じ人か。

    NPB公式の成績の表は名字だけのことがあるので、頭が合えばよいとする。
    """
    short, full = ("".join(x.split()).translate(_SAME_LETTERS) for x in (known, shown))
    return bool(short) and full.startswith(short)
