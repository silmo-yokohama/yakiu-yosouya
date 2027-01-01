# 仕様: PRC-preseason
# 設計: ARC-layers
"""過去の年を予想し直し、足し方ごとの当たり具合を比べる。"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from statistics import fmean

from yakiu.domain.preseason import DECISIONS, EVEN, TeamMaterial, league_factors


@dataclass(frozen=True, slots=True)
class PastLeague:
    """1年の1リーグぶん。開幕前に分かっていた材料と、その年の結果。"""

    year: int
    materials: Mapping[str, TeamMaterial]
    # 最後の順位の順
    actual: Sequence[str]
    # 引き分けを除いた勝率
    rates: Mapping[str, float]


@dataclass(frozen=True, slots=True)
class Score:
    """当たり具合。"""

    leagues: int
    champions: int
    exact: int
    teams: int
    # 順位のずれの平均
    gap: float
    # 勝ち数のずれの平均
    wins_gap: float


def score(past: Iterable[PastLeague], *, moves_share: float, age_share: float) -> Score:
    """出入りと年齢を、決めた割合だけ足したときの当たり具合。"""
    champions = 0
    gaps: list[int] = []
    wins_gaps: list[float] = []
    leagues = list(past)
    for league in leagues:
        factors = league_factors(league.materials, moves_share=moves_share, age_share=age_share)
        order = sorted(factors, key=lambda team: -factors[team].total)
        champions += order[0] == league.actual[0]
        for place, team in enumerate(order):
            gaps.append(abs(place - list(league.actual).index(team)))
            expected = DECISIONS * EVEN + factors[team].total
            wins_gaps.append(abs(expected - league.rates[team] * DECISIONS))
    return Score(
        leagues=len(leagues),
        champions=champions,
        exact=gaps.count(0),
        teams=len(gaps),
        gap=fmean(gaps),
        wins_gap=fmean(wins_gaps),
    )


def compare(
    past: Sequence[PastLeague], shares: Sequence[float]
) -> dict[tuple[float, float], Score]:
    """出入りと年齢の割合の組ごとの当たり具合。鍵は（出入り、年齢）。"""
    return {
        (moves, age): score(past, moves_share=moves, age_share=age)
        for moves in shares
        for age in shares
    }
