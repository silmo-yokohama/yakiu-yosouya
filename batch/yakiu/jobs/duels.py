# 仕様: PRC-backfill, PRC-stop
# 設計: ARC-services, DAT-past
"""前の年までの試合の結果と責任投手を、年ごとの少ない枚数のページから集める。"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace

from yakiu.domain.duels import Ledger, PastGame, season_of
from yakiu.domain.game import ScheduledGame
from yakiu.domain.teams import TEAMS
from yakiu.jobs.backfill import LAST_SEASON, Season, regular_games
from yakiu.jobs.ingest import Tools
from yakiu.sources.fetch import PageLimitError
from yakiu.sources.npb_pitchers import pitchers_path, read_pitchers
from yakiu.sources.page import PageError
from yakiu.store.database import Database
from yakiu.store.duels import load_ledger, save_season

# 集める最初の年（PRC-backfill）
FIRST_YEAR = 2023
# 終わりの年は昨季。昨季の試しで短い名前を直すのにも使う。first_part はここでは使わない
YEARS: Sequence[Season] = tuple(
    replace(LAST_SEASON, year=x) for x in range(FIRST_YEAR, LAST_SEASON.year + 1)
)


def collect_duels(
    database: Database,
    page: Callable[[str], str],
    years: Sequence[Season] = YEARS,
    *,
    teams: Mapping[str, str] = TEAMS,
) -> int:
    """まだ残していない年を、古い年から集める。今日の枚数に届いたら終わり、残りの年の数を返す。"""
    tools = Tools(database, page, lambda _path, _html: None, teams)
    done = {x.season for x in load_ledger(database).years}
    left = [x for x in years if x.year not in done]
    for season in tuple(left):
        try:
            found = _one_year(tools, season)
        except PageLimitError:
            break
        save_season(database, found)
        left.remove(season)
    return len(left)


def _one_year(tools: Tools, season: Season) -> Ledger:
    games = [_past_game(x) for x in regular_games(tools, season)]
    totals = {
        team: read_pitchers(tools.page(pitchers_path(season.year, team)), season.year, name)
        for name, team in tools.teams.items()
    }
    return season_of(season.year, games, totals)


def _past_game(row: ScheduledGame) -> PastGame:
    if row.home_runs is None or row.visitor_runs is None:
        message = f"{row.key.game_id} の得点を、日程から読めない"
        raise PageError(message)
    # 空のまま残すと、全員の合計が合わない年になり、集め直されない
    if row.home_runs != row.visitor_runs and not (row.winner and row.loser):
        message = f"{row.key.game_id} の責任投手を、日程から読めない"
        raise PageError(message)
    return PastGame(
        row.key.game_id,
        row.key.game_date,
        row.key.home,
        row.key.visitor,
        row.place,
        row.home_runs,
        row.visitor_runs,
        row.winner,
        row.loser,
    )
