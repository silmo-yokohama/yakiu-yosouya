# 仕様: PRC-scoring, PRC-lineup
"""予想の採点と、スタメンの予測の答え合わせ。"""

from collections.abc import Collection
from dataclasses import dataclass
from enum import StrEnum

from yakiu.domain.game import GameRecord, Side


class Mark(StrEnum):
    """採点の印。"""

    EXACT = "◎"
    HIT = "○"
    MISS = "×"


@dataclass(frozen=True, slots=True)
class Score:
    """両チームの得点。"""

    home: int
    visitor: int

    @property
    def winner(self) -> Side | None:
        """勝ったほう。引き分けは空。"""
        if self.home == self.visitor:
            return None
        return Side.HOME if self.home > self.visitor else Side.VISITOR

    @property
    def margin(self) -> int:
        return abs(self.home - self.visitor)


def score_of(game: GameRecord) -> Score | None:
    """採点に使うスコア。成立しなかった試合と、続きありの試合は空。"""
    if not game.status.has_result or game.home_runs is None or game.visitor_runs is None:
        return None
    return Score(game.home_runs, game.visitor_runs)


def grade(predicted: Score, game: GameRecord) -> Mark | None:
    """採点する。採点しない試合は空。"""
    actual = score_of(game)
    if actual is None:
        return None
    if predicted == actual:
        return Mark.EXACT
    return Mark.HIT if predicted.winner is actual.winner else Mark.MISS


def lineup_hits(predicted: Collection[str], game: GameRecord, side: Side) -> int | None:
    """予測したスタメンのうち、本番でも先発した人数。採点しない試合は空。"""
    if score_of(game) is None:
        return None
    actual = {line.player_id for line in game.batting if line.side is side and line.started}
    return len(actual & set(predicted))
