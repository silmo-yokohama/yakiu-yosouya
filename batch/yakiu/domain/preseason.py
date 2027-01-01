# 仕様: PRC-preseason
# 設計: ARC-layers
"""開幕前の順位予想の、チームの計算。勝ち数の内訳と、1位から6位になる割合を出す。"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import fmean
from typing import Protocol

from yakiu.domain.percent import to_percents
from yakiu.domain.standings import SEASON_GAMES
from yakiu.domain.teams import League

# 引き分けは3試合で置く（PRC-preseason）
TIES = 3
DECISIONS = SEASON_GAMES - TIES
EVEN = 0.5
# 得点と失点から勝率を見込む式の指数
RUNS_EXPONENT = 1.83
# 前の年の5割との差のうち、翌年に残ると見る割合（PRC-preseason）
KEEP = 0.58
# 出入りと年齢は、リーグの平均との差の半分だけを足す（PRC-preseason）
HALF = 0.5
# 二軍の勝率の、5割との差に掛ける数（PRC-preseason）
FARM_WEIGHT = 0.12
# 見込んだ力そのものが外れる幅。勝率の標準偏差（PRC-preseason）
STRENGTH_ERROR = 0.037
TRIALS = 20_000
# セ・リーグに DH がある最初の年（PRC-preseason）
DH_FROM = 2027


class Dice(Protocol):
    """乱数のもと。同じ種なら同じ答えになるように、外から渡す。"""

    def gauss(self, mu: float = 0.0, sigma: float = 1.0) -> float: ...

    def binomialvariate(self, n: int = 1, p: float = 0.5) -> int: ...

    def random(self) -> float: ...


@dataclass(frozen=True, slots=True)
class TeamMaterial:
    """1球団ぶんの材料。単位のあるものは、どれも勝ち数。"""

    runs_for: int
    runs_against: int
    # 入った選手から出た選手を引いた、翌年の WAR の見込み
    moves: float
    # 主力の年齢から見た、伸びる分と落ちる分の合計
    age: float
    # DH で増える WAR。DH がもとからあるリーグでは空
    dh: float | None
    # 直近2年の二軍の勝率
    farm: tuple[float, float]


@dataclass(frozen=True, slots=True)
class Factors:
    """70勝70敗から、何勝ぶん足し引きしたか。"""

    base: float
    moves: float
    age: float
    dh: float | None
    farm: float

    @property
    def total(self) -> float:
        return self.base + self.moves + self.age + (self.dh or 0.0) + self.farm

    @property
    def expected_wins(self) -> float:
        """引き分けを除いた試合の、勝ちの見込み。"""
        return DECISIONS * EVEN + self.total


@dataclass(frozen=True, slots=True)
class TeamForecast:
    team: str
    # 引き分けを除いた試合の、勝ちの見込み
    expected_wins: float
    factors: Factors
    # 1位から6位になる割合（%）。合計はちょうど100
    finish: tuple[int, ...]

    @property
    def wins(self) -> int:
        return round(self.expected_wins)

    @property
    def losses(self) -> int:
        return DECISIONS - self.wins


def dh_counts(league: League, year: int) -> bool:
    """DH の内訳を出す年とリーグか。パ・リーグは、もとから DH があるので出さない。"""
    return league is League.CENTRAL and year >= DH_FROM


def runs_rate(runs_for: int, runs_against: int) -> float:
    """得点と失点から見込む勝率。"""
    if runs_for <= 0 or runs_against <= 0:
        message = "得点と失点は1以上"
        raise ValueError(message)
    against: float = (runs_against / runs_for) ** RUNS_EXPONENT
    return 1 / (1 + against)


def league_factors(
    materials: Mapping[str, TeamMaterial], *, moves_share: float = HALF, age_share: float = HALF
) -> dict[str, Factors]:
    """1リーグぶんの内訳。割合を引数にしてあるのは、過去の年で足し方を試すため。"""
    mean_moves = fmean(each.moves for each in materials.values())
    mean_age = fmean(each.age for each in materials.values())
    gains = [each.dh for each in materials.values() if each.dh is not None]
    if gains and len(gains) != len(materials):
        message = "DH の材料が、そろっていない球団がある"
        raise ValueError(message)
    mean_dh = fmean(gains) if gains else 0.0
    return {
        team: Factors(
            base=(runs_rate(each.runs_for, each.runs_against) - EVEN) * KEEP * DECISIONS,
            moves=(each.moves - mean_moves) * moves_share,
            age=(each.age - mean_age) * age_share,
            dh=None if each.dh is None else each.dh - mean_dh,
            farm=(fmean(each.farm) - EVEN) * FARM_WEIGHT * DECISIONS,
        )
        for team, each in materials.items()
    }


def by_expected_wins(factors: Mapping[str, Factors]) -> list[str]:
    """勝ちの見込みが多い順の球団。"""
    return sorted(factors, key=lambda team: -factors[team].expected_wins)


def finish_shares(wins: Sequence[float], dice: Dice, trials: int = TRIALS) -> list[list[float]]:
    """シーズンを何度も動かし、球団ごとに、1位から順にその順位になった割合（合計1）を返す。"""
    count = len(wins)
    table = [[0] * count for _ in wins]
    for _ in range(trials):
        season = []
        for index, expected in enumerate(wins):
            rate = dice.gauss(expected / DECISIONS, STRENGTH_ERROR)
            won = dice.binomialvariate(DECISIONS, min(max(rate, 0.0), 1.0))
            # 勝ち数が並んだら、くじで決める。どちらかの球団に寄せないため
            season.append((-won, dice.random(), index))
        for place, (_, _, index) in enumerate(sorted(season)):
            table[index][place] += 1
    return [[each / trials for each in row] for row in table]


def forecast(
    materials: Mapping[str, TeamMaterial], dice: Dice, trials: int = TRIALS
) -> tuple[TeamForecast, ...]:
    """1リーグぶんの予想。勝ちの見込みが多い順に並べる。"""
    factors = league_factors(materials)
    order = by_expected_wins(factors)
    shares = finish_shares([factors[team].expected_wins for team in order], dice, trials)
    return tuple(
        TeamForecast(team, factors[team].expected_wins, factors[team], to_percents(row))
        for team, row in zip(order, shares, strict=True)
    )


@dataclass(frozen=True, slots=True)
class KeyPlayerEffect:
    """キーマンが良い年を送ったときに、どれだけ変わるか。"""

    added_wins: float
    # 前とあと。優勝と、3位以内の割合（%）
    title: tuple[int, int]
    top3: tuple[int, int]
    rank: tuple[int, int]


def key_player_effect(
    league: Sequence[TeamForecast],
    team: str,
    added_wins: float,
    dice: Dice,
    trials: int = TRIALS,
) -> KeyPlayerEffect:
    """ほかの球団はそのままで、team だけに勝ちを足して計算し直す。"""
    index = next(i for i, each in enumerate(league) if each.team == team)
    before = league[index]
    wins = [each.expected_wins for each in league]
    wins[index] += added_wins
    after = to_percents(finish_shares(wins, dice, trials)[index])
    return KeyPlayerEffect(
        added_wins=added_wins,
        title=(before.finish[0], after[0]),
        top3=(sum(before.finish[:3]), sum(after[:3])),
        rank=(index + 1, 1 + sum(each > wins[index] for each in wins)),
    )
