# 仕様: PRC-estimate, PRC-dh, PRC-trouble
"""前の日までの記録から、1試合の得点の見込みと勝つ確率を出す。"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from statistics import fmean

from yakiu.domain.estimate import (
    AVERAGE_INDEX,
    FULL_INNINGS,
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


@dataclass(frozen=True, slots=True)
class Settings:
    """シーズンの間は変えない計算の決め方。"""

    weights: Weights = SPEC_WEIGHTS
    # 投手ごとの FIP- と投球回を、今季、昨季の順に並べたもの。空なら、失点率で代える
    qualities: Mapping[str, tuple[Sample, ...]] | None = None
    extra_innings: int = EXTRA_INNINGS


@dataclass(frozen=True, slots=True)
class Forecast:
    """1試合の計算の結果。"""

    estimate: Estimate
    odds: ScoreOdds
    includes_last_season: bool


SPEC_SETTINGS = Settings()


def book_of(
    this: Iterable[GameRecord], leagues: Mapping[str, League], last: Season = NO_SEASON
) -> Book:
    """this は今季の前の日までの試合、last は昨季の成績（指名打者の直しを済ませたもの）。"""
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
    """1試合を計算する。先発が分からない試合と、平均を作れない試合は空。

    absences は、代わりに出る選手から休む選手を引いた、1試合あたりの WAR の合計。
    """
    key = plan.key
    teams = {Side.HOME: key.home, Side.VISITOR: key.visitor}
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
        if team in book.mixed or _needs_last(player, book, settings):
            with_last.add(side)
        sheets[side] = TeamSheet(
            attack=totals.scored / totals.games - mean.scored,
            defence=totals.allowed / totals.games - mean.allowed,
            starter_index=fill(AVERAGE_INDEX, *_qualities(player, team, book, settings)),
            starter_innings=_starter_innings(player, book, mean),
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
    return Forecast(
        found,
        score_odds(found.home, found.visitor, settings.extra_innings),
        includes_last_season=bool(with_last),
    )


def _qualities(player: str, team: str, book: Book, settings: Settings) -> tuple[Sample, ...]:
    """先発の力を、今季、昨季の順に。FIP- がなければ、失点率を同じ読み方に直して使う。"""
    if settings.qualities is not None:
        return settings.qualities.get(player, ())
    league = book.leagues[team]
    found = []
    for season, means in ((book.this, book.means), (book.last, book.last_means)):
        pitching = season.pitchers.get(player, Pitching())
        mean = means.get(league)
        if pitching.outs and mean and mean.runs_per_out:
            index = pitching.runs / pitching.outs / mean.runs_per_out * AVERAGE_INDEX
            found.append(Sample(index, pitching.innings))
    return tuple(found)


def _needs_last(player: str, book: Book, settings: Settings) -> bool:
    """先発の力か投球回に、昨季の成績を使うか。"""
    this, last = (x.pitchers.get(player, Pitching()) for x in (book.this, book.last))
    seasons = (settings.qualities or {}).get(player, ())
    return (this.innings < FULL_INNINGS and last.outs > 0) or (
        len(seasons) > 1 and seasons[0].innings < FULL_INNINGS and seasons[1].innings > 0
    )


def _starter_innings(player: str, book: Book, mean: LeagueMean) -> float:
    """先発が投げる見込みの回。先発の力と同じように、100回に足りないぶんを昨季、リーグ平均で埋める。"""
    return fill(
        mean.starter_innings,
        *(
            Sample(one.start_outs / OUTS_PER_INNING / one.starts, one.start_outs / OUTS_PER_INNING)
            for season in (book.this, book.last)
            if (one := season.pitchers.get(player, Pitching())).starts
        ),
    )
