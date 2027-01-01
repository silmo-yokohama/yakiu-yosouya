# 仕様: PRC-replay, PRC-estimate, PRC-lineup, PRC-dh
"""終わったシーズンの試合を、その朝に分かっていた記録だけで計算し直し、当たり具合を数える。"""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from itertools import groupby
from statistics import fmean

from yakiu.domain.dh import is_without_dh
from yakiu.domain.estimate import Sample
from yakiu.domain.forecast import NO_FIP, SPEC_SETTINGS, Forecast, Settings, book_of, forecast
from yakiu.domain.game import DayPlan, GameRecord, RosterMove, Side, leader
from yakiu.domain.lineup import Matchup, predict_lineup
from yakiu.domain.pairing import SLOTS
from yakiu.domain.scoring import lineup_hits, score_of
from yakiu.domain.season import NO_SEASON, Season
from yakiu.domain.teams import League


@dataclass(frozen=True, slots=True)
class Span:
    """first から until の前の日まで。"""

    first: date
    until: date


@dataclass(frozen=True, slots=True)
class GameTrial:
    """計算し直した1試合。"""

    game: GameRecord
    forecast: Forecast


@dataclass(frozen=True, slots=True)
class Summary:
    """当たり具合。"""

    games: int
    # 引き分けを除いた試合と、そのうち勝つ確率の高いほうが勝った試合
    decided: int
    hits: int
    # チームごとの、得点の見込みと実際の得点の差（絶対値）の平均
    run_error: float


@dataclass(frozen=True, slots=True)
class Extras:
    """試合の記録のほかに、試しに使う数字。"""

    # その前の年の成績
    last: Season = NO_SEASON
    # 試合の番号ごとの、代わりに出る選手から休む選手を引いた、1試合あたりの WAR の合計
    absences: Mapping[str, Mapping[Side, float]] = field(default_factory=dict)
    # 日ごとの、その朝までの今季の FIP- と投球回。昨季の FIP- で試すときは、いっしょに渡す。
    # 渡さないと、今季の投球が先発の力に入らず、失点率より不利な比べ方になる
    fip: Mapping[date, Mapping[str, Sample]] = field(default_factory=dict)


NO_EXTRAS = Extras()


def _mornings(
    games: Sequence[GameRecord], span: Span
) -> Iterator[tuple[date, list[GameRecord], list[GameRecord]]]:
    """試合のある日ごとに、その日と、前の日までに終わった試合と、その日の試合。"""
    played = [x for x in games if x.ended_on is not None and score_of(x) is not None]
    played.sort(key=lambda x: (x.key.game_date, x.key.game_id))
    for day, today in groupby(played, key=lambda x: x.key.game_date):
        if span.first <= day < span.until:
            yield day, [x for x in played if x.ended_on and x.ended_on < day], list(today)


def run_trial(
    games: Sequence[GameRecord],
    span: Span,
    leagues: Mapping[str, League],
    settings: Settings = SPEC_SETTINGS,
    extras: Extras = NO_EXTRAS,
) -> tuple[GameTrial, ...]:
    """実際の先発を予告の代わりにして計算する（PRC-replay）。材料のそろわない試合は飛ばす。"""
    found = []
    for day, past, today in _mornings(games, span):
        book = book_of(past, leagues, extras.last, extras.fip.get(day, NO_FIP))
        for game in today:
            plan = DayPlan(game.key, game.place, game.starters())
            made = forecast(plan, book, settings, extras.absences.get(game.key.game_id))
            if made:
                found.append(GameTrial(game, made))
    return tuple(found)


def summarize(trials: Sequence[GameTrial]) -> Summary:
    """1試合もなければ、差は0。"""
    decided = hits = 0
    errors = []
    for trial in trials:
        score = score_of(trial.game)
        if score is None:
            continue
        expected = trial.forecast.estimate
        errors += [abs(expected.home - score.home), abs(expected.visitor - score.visitor)]
        if score.winner is not None:
            decided += 1
            # 画面の%は丸めてあるので、得点の見込みの大きいほうを、計算で勝つと出たほうとする
            favorite = leader(expected.home, expected.visitor)
            hits += favorite is score.winner
    return Summary(len(trials), decided, hits, fmean(errors) if errors else 0.0)


@dataclass(frozen=True, slots=True)
class LineupSummary:
    """スタメンの予測の当たり具合。"""

    hits: int
    starters: int


def run_lineup_trial(
    games: Sequence[GameRecord],
    moves: Sequence[RosterMove],
    span: Span,
    leagues: Mapping[str, League],
) -> LineupSummary:
    """スタメンを予測し直して数える。指名打者のなかったセ・リーグの球場では8人を予測する。"""
    hits = starters = 0
    for day, past, today in _mornings(games, span):
        known = [move for move in moves if move.move_date < day]
        for game in today:
            pitchers = game.starter_ids()
            size = SLOTS - is_without_dh(game, leagues)
            for side in Side:
                predicted = predict_lineup(
                    Matchup(
                        game.key.team_of(side), pitchers.get(side, ""), pitchers.get(side.other, "")
                    ),
                    past,
                    moves=known,
                    size=size,
                )
                if predicted:
                    hits += lineup_hits([x.player_id for x in predicted], game, side) or 0
                    starters += size
    return LineupSummary(hits, starters)
