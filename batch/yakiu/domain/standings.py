# 仕様: PRC-standings, SCR-top
"""順位表、直近5試合、貯金、優勝と順位の決定。"""

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from fractions import Fraction
from itertools import groupby

from yakiu.domain.game import Competition, GameRecord, Side
from yakiu.domain.scoring import score_of
from yakiu.domain.season import COUNTED
from yakiu.domain.teams import LEAGUE_OF, League

# 1球団の公式戦の数。2027年の日程の補足説明（NPB公式）による
SEASON_GAMES = 143
RECENT_GAMES = 5


class Outcome(StrEnum):
    """1つのチームから見た、試合の結果。"""

    WIN = "win"
    LOSS = "loss"
    DRAW = "draw"


@dataclass(frozen=True, slots=True)
class Played:
    """1つのチームから見た、1試合。"""

    day: date
    opponent: str
    competition: Competition
    outcome: Outcome


@dataclass(frozen=True, slots=True)
class Row:
    """順位表の1行。"""

    team: str
    wins: int
    losses: int
    draws: int
    # 首位との差。勝率で並べるので、首位より貯金の多いチームは負の数になる
    gap: Fraction
    # 古い順の直近5試合
    recent: tuple[Outcome, ...]

    @property
    def savings(self) -> int:
        return self.wins - self.losses

    @property
    def rate(self) -> Fraction:
        return _rate(self.wins, self.losses)

    @property
    def games(self) -> int:
        return self.wins + self.losses + self.draws


def _rate(wins: int, losses: int) -> Fraction:
    """勝率。引き分けは数えない。勝ちも負けもなければ0。"""
    return Fraction(wins, wins + losses) if wins + losses else Fraction(0)


def _count(played: Iterable[Played], outcome: Outcome) -> int:
    return sum(one.outcome is outcome for one in played)


def _rate_of(played: Sequence[Played]) -> Fraction:
    return _rate(_count(played, Outcome.WIN), _count(played, Outcome.LOSS))


def results_of(games: Iterable[GameRecord]) -> Mapping[str, tuple[Played, ...]]:
    """チームごとの、終わった順の試合。続きをやった試合は、終わった日で並べる。"""
    found: defaultdict[str, list[Played]] = defaultdict(list)
    for game in sorted(games, key=lambda x: (x.ended_on or x.key.game_date, x.key.game_id)):
        score = score_of(game)
        if score is None or game.competition not in COUNTED:
            continue
        day = game.ended_on or game.key.game_date
        for side in Side:
            if score.winner is None:
                outcome = Outcome.DRAW
            else:
                outcome = Outcome.WIN if score.winner is side else Outcome.LOSS
            found[game.key.team_of(side)].append(
                Played(day, game.key.team_of(side.other), game.competition, outcome)
            )
    return {team: tuple(played) for team, played in found.items()}


type Results = Mapping[str, Sequence[Played]]
# 並んだチームを比べる数。大きいほうが上
type Rule = Callable[[str, Sequence[str], Results], Fraction]


def _by_wins(team: str, _: Sequence[str], results: Results) -> Fraction:
    return Fraction(_count(results.get(team, ()), Outcome.WIN))


def _by_each_other(team: str, tied: Sequence[str], results: Results) -> Fraction:
    return _rate_of([x for x in results.get(team, ()) if x.opponent in tied])


def _by_league(team: str, _: Sequence[str], results: Results) -> Fraction:
    return _rate_of([x for x in results.get(team, ()) if x.competition is Competition.REGULAR])


# 勝率が同じときに比べる順。全部同じなら、前の年の順位で決める。NPB公式の開催概要による
# （セは2025年、パは2022年の、クライマックスシリーズのページ）。変わっていないかを毎年見る
TIE_RULES: Mapping[League, tuple[Rule, ...]] = {
    League.CENTRAL: (_by_wins, _by_each_other, _by_league),
    League.PACIFIC: (_by_each_other, _by_league),
}


def _ordered(tied: Sequence[str], rules: Sequence[Rule], results: Results) -> list[str]:
    """並んだチームを、規則の順に比べて分ける。tied は前の年の順位の順に渡す。"""
    if len(tied) == 1 or not rules:
        return list(tied)
    values = {team: rules[0](team, tied, results) for team in tied}
    ranked = sorted(tied, key=lambda team: -values[team])
    return [
        team
        for _, group in groupby(ranked, key=lambda team: values[team])
        for team in _ordered(list(group), rules[1:], results)
    ]


def standings(results: Results, last_order: Sequence[str], league: League) -> tuple[Row, ...]:
    """1つのリーグの順位表。last_order は、そのリーグの球団を前の年の順位の順に並べたもの。"""
    # 球団が欠けた順位表を、気づかずに出さないため
    if sorted(last_order) != sorted(team for team, where in LEAGUE_OF.items() if where is league):
        message = "前の年の順位に、リーグの球団がちょうど1回ずつ入っていない"
        raise ValueError(message)

    def by_rate(team: str, _: Sequence[str], played: Results) -> Fraction:
        return _rate_of(played.get(team, ()))

    order = _ordered(last_order, (by_rate, *TIE_RULES[league]), results)
    counts = {
        team: tuple(_count(results.get(team, ()), outcome) for outcome in Outcome) for team in order
    }
    top_wins, top_losses, _ = counts[order[0]]
    rows = []
    for team in order:
        wins, losses, draws = counts[team]
        rows.append(
            Row(
                team,
                wins,
                losses,
                draws,
                gap=Fraction((top_wins - top_losses) - (wins - losses), 2),
                recent=tuple(x.outcome for x in results.get(team, ())[-RECENT_GAMES:]),
            )
        )
    return tuple(rows)


def savings_line(played: Iterable[Played]) -> tuple[tuple[date, int], ...]:
    """試合のあった日ごとの、その日までの貯金。"""
    points: dict[date, int] = {}
    savings = 0
    for one in played:
        savings += {Outcome.WIN: 1, Outcome.LOSS: -1, Outcome.DRAW: 0}[one.outcome]
        points[one.day] = savings
    return tuple(points.items())


def decided_ranks(
    rows: Sequence[Row], season_games: int = SEASON_GAMES, *, over: bool = False
) -> Mapping[str, int]:
    """残り試合がどうなっても変わらない順位。1 が優勝。決まっていないチームは入れない。

    全部負けても、相手が全部勝ったときの勝率を上回るときだけ「上」と決める。勝率が並ぶ余地があるうちは、
    並んだときの決まりで上になる場合でも、決まったと言わない。早く言いすぎないため。どちらも全試合を終えて
    並んだときは、表の順で決める。rows は順位表の順に渡す。

    over は、残り試合を打ち切って、シーズンが終わったとき。
    """
    if over:
        return {row.team: rank for rank, row in enumerate(rows, 1)}
    left = {row.team: max(0, season_games - row.games) for row in rows}
    worst = {row.team: _rate(row.wins, row.losses + left[row.team]) for row in rows}
    best = {row.team: _rate(row.wins + left[row.team], row.losses) for row in rows}
    place = {row.team: index for index, row in enumerate(rows)}

    def is_above(team: str, other: str) -> bool:
        if left[team] == left[other] == 0 and worst[team] == worst[other]:
            return place[team] < place[other]
        return worst[team] > best[other]

    ranks = {}
    for team in place:
        others = [other for other in place if other != team]
        above = sum(is_above(other, team) for other in others)
        below = sum(is_above(team, other) for other in others)
        if above + below == len(others):
            ranks[team] = above + 1
    return ranks
