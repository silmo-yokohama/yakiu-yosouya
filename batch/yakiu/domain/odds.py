# 仕様: PRC-estimate, PRC-pick, SCR-game
"""得点の見込みから、勝つ確率とスコアの出やすさを計算する。"""

from collections import defaultdict
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from functools import cached_property
from math import exp, lgamma, log

from yakiu.domain.estimate import INNINGS
from yakiu.domain.game import Side
from yakiu.domain.percent import WHOLE, to_percents
from yakiu.domain.scoring import Score

# 1試合の得点の散らばり。得点は負の二項分布で、小さいほど0点と大量点が増える。
# 平均3.5点の両チームで、PRC-pick の表にある実際の割合（どちらかが0点、10点以上、4点差以上）に近い値
SPREAD = 2.8
# 公式戦の延長の回の数（9回のあと12回まで）。その年の規定に合わせて引数で変えられる
EXTRA_INNINGS = 3
# 4点差以上を、大差とする
BIG_MARGIN = 4
# 表に出す、出やすいスコアの数
TOP_SCORES = 5
# ここまでの得点を1点ずつ数える。これより上は、ほとんど出ないので最後の1つにまとめる
_MOST_RUNS = 30
_MOST_INNING_RUNS = 12


@dataclass(frozen=True, slots=True)
class Chance:
    """勝つ確率と引き分けの確率（%）。足すと100。"""

    home: int
    visitor: int
    draw: int

    @property
    def gap(self) -> int:
        """勝つ確率の差（ポイント）。"""
        return abs(self.home - self.visitor)

    @property
    def favorite(self) -> Side | None:
        """計算で勝つと出たほう。同じなら空。"""
        if self.home == self.visitor:
            return None
        return Side.HOME if self.home > self.visitor else Side.VISITOR


@dataclass(frozen=True)
class ScoreOdds:
    """最終スコアごとの確率。"""

    shares: Mapping[Score, float]

    def share(self, matches: Callable[[Score], bool]) -> float:
        return sum(share for score, share in self.shares.items() if matches(score))

    @cached_property
    def chance(self) -> Chance:
        sides = (Side.HOME, Side.VISITOR, None)
        home, visitor, draw = to_percents(
            [
                sum(share for score, share in self.shares.items() if score.winner is side)
                for side in sides
            ]
        )
        return Chance(home, visitor, draw)

    def top(self, count: int = TOP_SCORES) -> tuple[tuple[Score, float], ...]:
        """出やすい順のスコアと、その確率（%）。同じ確率なら、点の少ないほうを先にする。"""
        ranked = sorted(
            self.shares.items(), key=lambda x: (-x[1], x[0].home + x[0].visitor, x[0].home)
        )
        return tuple((score, share * WHOLE) for score, share in ranked[:count])

    def percent_of(self, score: Score) -> float:
        return self.shares.get(score, 0.0) * WHOLE

    @property
    def big_margin(self) -> float:
        """4点差以上つく確率（%）。"""
        return self.share(lambda score: score.margin >= BIG_MARGIN) * WHOLE


def score_odds(home: float, visitor: float, extra_innings: int = EXTRA_INNINGS) -> ScoreOdds:
    """両チームの得点の見込みから、最終スコアの確率を出す。

    9回で同点なら、延長を1回ずつ進める。ホームが勝ち越した時点で終わるので、延長のホームの勝ちは1点差になる。
    """
    if min(home, visitor) <= 0:
        message = "得点の見込みは0より大きくなければならない"
        raise ValueError(message)
    by_runs = [_runs(mean, SPREAD, _MOST_RUNS) for mean in (home, visitor)]
    shares: defaultdict[Score, float] = defaultdict(float)
    tied: dict[int, float] = {}
    for scored, home_share in enumerate(by_runs[0]):
        for allowed, visitor_share in enumerate(by_runs[1]):
            if scored == allowed:
                tied[scored] = home_share * visitor_share
            else:
                shares[Score(scored, allowed)] = home_share * visitor_share
    inning = list(_extra_inning(home, visitor))
    for _ in range(extra_innings):
        still: defaultdict[int, float] = defaultdict(float)
        for runs, share in tied.items():
            for added, part in inning:
                if added.winner is None:
                    still[runs + added.home] += share * part
                else:
                    shares[Score(runs + added.home, runs + added.visitor)] += share * part
        tied = dict(still)
    for runs, share in tied.items():
        shares[Score(runs, runs)] += share
    return ScoreOdds(dict(shares))


def _extra_inning(home: float, visitor: float) -> Iterator[tuple[Score, float]]:
    """延長の1回の得点と、その確率。"""
    # 散らばりも9つに分けると、9回ぶんを足したときに1試合の分布へ戻る
    spread = SPREAD / INNINGS
    bottom = _runs(home / INNINGS, spread, _MOST_INNING_RUNS)
    for lead, share in enumerate(_runs(visitor / INNINGS, spread, _MOST_INNING_RUNS)):
        for runs in range(lead + 1):
            yield Score(runs, lead), share * bottom[runs]
        yield Score(lead + 1, lead), share * (1 - sum(bottom[: lead + 1]))


def _runs(mean: float, spread: float, most: int) -> list[float]:
    """0点から most 点までの確率。平均が mean の負の二項分布。"""
    stay = spread / (spread + mean)
    shares = [
        exp(
            lgamma(runs + spread)
            - lgamma(spread)
            - lgamma(runs + 1)
            + spread * log(stay)
            + runs * log(1 - stay)
        )
        for runs in range(most)
    ]
    return [*shares, max(0.0, 1 - sum(shares))]
