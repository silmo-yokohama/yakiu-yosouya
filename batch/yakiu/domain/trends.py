# 仕様: PRC-pick
"""過去の予想と結果を、AI に渡す傾向にまとめる。計算の式には入れない。"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from statistics import fmean

from yakiu.domain.estimate import Material
from yakiu.domain.game import Side
from yakiu.domain.pick import Swing, swings_of
from yakiu.domain.scoring import Score

# これより少ない試合からは、傾向を出さない
ENOUGH_GAMES = 10


@dataclass(frozen=True, slots=True)
class Past:
    """採点の済んだ1試合。"""

    home: str
    visitor: str
    predicted: Score
    actual: Score
    # 予想の理由に使った材料と、有利と見たチーム
    reasons: Mapping[Material, Side] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Tally:
    """当たりの数と、数えた試合の数。"""

    hits: int
    games: int


@dataclass(frozen=True, slots=True)
class Trends:
    """10試合以上たまったものだけが入る。"""

    # 球団ごとの、実際の得点から予想の得点を引いた数の平均。正なら、予想より多く取っている
    runs: Mapping[str, float]
    # 理由ごとの、有利と見たチームが勝った数
    reasons: Mapping[Material, Tally]
    # 振り方ごとの、勝敗が当たり、スコアもその形になった数
    swings: Mapping[Swing, Tally]


def _tallies[Key](found: Mapping[Key, list[bool]]) -> dict[Key, Tally]:
    return {
        key: Tally(sum(hits), len(hits)) for key, hits in found.items() if len(hits) >= ENOUGH_GAMES
    }


def trends_of(past: Iterable[Past]) -> Trends:
    runs: defaultdict[str, list[int]] = defaultdict(list)
    reasons: defaultdict[Material, list[bool]] = defaultdict(list)
    swings: defaultdict[Swing, list[bool]] = defaultdict(list)
    for game in past:
        runs[game.home].append(game.actual.home - game.predicted.home)
        runs[game.visitor].append(game.actual.visitor - game.predicted.visitor)
        for material, side in game.reasons.items():
            # 引き分けは、有利と見たチームが勝っていないので、外れに数える
            reasons[material].append(game.actual.winner is side)
        for swing in swings_of(game.predicted):
            # 逆のチームが大勝したときは、形が同じでも当たりとしない
            same = game.actual.winner is game.predicted.winner
            swings[swing].append(same and swing in swings_of(game.actual))
    return Trends(
        runs={team: fmean(x) for team, x in runs.items() if len(x) >= ENOUGH_GAMES},
        reasons=_tallies(reasons),
        swings=_tallies(swings),
    )
