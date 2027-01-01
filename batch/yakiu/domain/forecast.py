# 仕様: PRC-estimate, PRC-dh, PRC-trouble
"""前の日までの記録から、1試合の得点の見込みと勝つ確率を出す。"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from statistics import fmean

from yakiu.domain.estimate import (
    AVERAGE_INDEX,
    SPEC_WEIGHTS,
    Estimate,
    Sample,
    TeamSheet,
    Weights,
    estimate,
    fill,
)
from yakiu.domain.game import OUTS_PER_INNING, DayPlan, GameRecord, Side
from yakiu.domain.odds import EXTRA_INNINGS, ScoreOdds, score_odds
from yakiu.domain.season import FILL_GAMES, NO_SEASON, Pitching, Season, Totals, season_of
from yakiu.domain.teams import League


@dataclass(frozen=True, slots=True)
class LeagueMean:
    """リーグの平均。"""

    scored: float
    allowed: float
    # 9回あたりではなく、アウト1つあたりの失点
    runs_per_out: float
    # 先発が投げる回
    starter_innings: float


@dataclass(frozen=True, slots=True)
class Book:
    """その日の朝までの成績をまとめたもの。1日に1つ作り、全部の試合で使う。"""

    teams: Mapping[str, Totals]
    leagues: Mapping[str, League]
    means: Mapping[League, LeagueMean]
    # 昨季だけの平均。昨季の投手の成績は、昨季の平均と比べる
    last_means: Mapping[League, LeagueMean]
    this: Season
    last: Season
    # 昨季の成績を混ぜたチーム。「昨季を含む」と出す
    mixed: frozenset[str]
    # 投手ごとの、その日の朝までの今季の FIP- と投球回。last_fip を使うときだけ見る
    fip: Mapping[str, Sample]


@dataclass(frozen=True, slots=True)
class Settings:
    """シーズンの間は変えない計算の決め方。"""

    weights: Weights = SPEC_WEIGHTS
    # 投手ごとの、昨季の FIP- と投球回。空なら、先発の力は失点率で代える。
    # 今季の FIP- は日ごとに変わるので、ここではなく Book に入れる
    last_fip: Mapping[str, Sample] | None = None
    extra_innings: int = EXTRA_INNINGS


@dataclass(frozen=True, slots=True)
class Forecast:
    """1試合の計算の結果。"""

    estimate: Estimate
    odds: ScoreOdds
    includes_last_season: bool


SPEC_SETTINGS = Settings()
NO_FIP: Mapping[str, Sample] = {}


def book_of(
    this: Iterable[GameRecord],
    leagues: Mapping[str, League],
    last: Season = NO_SEASON,
    fip: Mapping[str, Sample] = NO_FIP,
) -> Book:
    """this は今季の前の日までの試合、last は昨季の成績（指名打者の直しを済ませたもの）。

    fip も、前の日までの試合から出したものだけを渡す。
    """
    season = season_of(this)
    teams = {
        team: season.teams.get(team, Totals()).filled(last.teams.get(team, Totals()))
        for team in leagues
    }
    mixed = {
        team
        for team in leagues
        if team in last.teams and season.teams.get(team, Totals()).games < FILL_GAMES
    }
    return Book(
        teams,
        leagues,
        _means(teams, leagues),
        _means(last.teams, leagues),
        season,
        last,
        frozenset(mixed),
        fip,
    )


def _means(
    teams: Mapping[str, Totals], leagues: Mapping[str, League]
) -> Mapping[League, LeagueMean]:
    """リーグごとの平均。どのチームにも記録がないリーグは、平均を作れないので入れない。"""
    means = {}
    for league in League:
        played = [x for team, x in teams.items() if leagues[team] is league and x.games]
        if played:
            total = Totals()
            for one in played:
                total = total.plus(one)
            means[league] = LeagueMean(
                scored=fmean(x.scored / x.games for x in played),
                allowed=fmean(x.allowed / x.games for x in played),
                runs_per_out=total.allowed / total.outs if total.outs else 0.0,
                starter_innings=total.start_outs / total.games / OUTS_PER_INNING,
            )
    return means


def forecast(
    plan: DayPlan,
    book: Book,
    settings: Settings = SPEC_SETTINGS,
    absences: Mapping[Side, float] | None = None,
) -> Forecast | None:
    """1試合を計算する。先発が分からない試合、平均を作れない試合、見込みが0点以下の試合は空。

    absences は、代わりに出る選手から休む選手を引いた、1試合あたりの WAR の合計。
    """
    key = plan.key
    teams = {side: key.team_of(side) for side in Side}
    starters = {starter.side: starter.player_id for starter in plan.starters}
    sheets = {}
    with_last = set()
    for side, team in teams.items():
        # 名前だけ分かって番号がない先発は、成績とつなげられない。平均とみなさず、予想を出さない
        player = starters.get(side)
        mean = book.means.get(book.leagues[team])
        totals = book.teams[team]
        if player is None or mean is None or not totals.games:
            return None
        strength = fill(AVERAGE_INDEX, *_strengths(player, team, book, settings))
        innings = fill(mean.starter_innings, *_innings_per_start(player, book))
        if team in book.mixed or strength.uses_last or innings.uses_last:
            with_last.add(side)
        sheets[side] = TeamSheet(
            attack=totals.scored / totals.games - mean.scored,
            defence=totals.allowed / totals.games - mean.allowed,
            starter_index=strength.value,
            starter_innings=innings.value,
            absence=(absences or {}).get(side, 0.0),
        )
    # 交流戦と日本シリーズは、両方のリーグの平均の間を取る
    base = fmean(book.means[book.leagues[team]].scored for team in teams.values())
    found = estimate(
        base,
        sheets[Side.HOME],
        sheets[Side.VISITOR],
        book.teams[key.home].park,
        settings.weights,
    )
    # 点の入らない試合は計算できない。無理に直さず、予想を出さない（PRC-trouble）
    if min(found.home, found.visitor) <= 0:
        return None
    return Forecast(
        found,
        score_odds(found.home, found.visitor, settings.extra_innings),
        includes_last_season=bool(with_last),
    )


def _strengths(
    player: str, team: str, book: Book, settings: Settings
) -> tuple[Sample | None, Sample | None]:
    """先発の力を、今季、昨季の順に。FIP- を使わないときは、失点率を同じ読み方に直す。"""
    if settings.last_fip is not None:
        return book.fip.get(player), settings.last_fip.get(player)
    league = book.leagues[team]
    return (
        _runs_index(book.this.pitchers.get(player), book.means.get(league)),
        _runs_index(book.last.pitchers.get(player), book.last_means.get(league)),
    )


def _runs_index(pitching: Pitching | None, mean: LeagueMean | None) -> Sample | None:
    """失点率を、同じ年の同じリーグの平均と比べた数。"""
    if not pitching or not pitching.outs or not mean or not mean.runs_per_out:
        return None
    index = pitching.runs / pitching.outs / mean.runs_per_out * AVERAGE_INDEX
    return Sample(index, pitching.innings)


def _innings_per_start(player: str, book: Book) -> tuple[Sample | None, Sample | None]:
    """先発した試合で投げた回を、今季、昨季の順に。救援で投げた回は数えない。"""
    this, last = (x.pitchers.get(player) for x in (book.this, book.last))
    return _per_start(this), _per_start(last)


def _per_start(pitching: Pitching | None) -> Sample | None:
    if not pitching or not pitching.starts:
        return None
    innings = pitching.start_outs / OUTS_PER_INNING
    return Sample(innings / pitching.starts, innings)
