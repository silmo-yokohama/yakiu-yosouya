# 仕様: PRC-backfill, PRC-materials
# 設計: DAT-past
"""前の年までの試合の結果と、投手の一覧を書く、読む。"""

from collections.abc import Sequence
from dataclasses import astuple
from datetime import date

from yakiu.domain.duels import Ledger, PastGame, PitcherYear
from yakiu.store.database import Database, transaction


def save_season(database: Database, season: Ledger) -> None:
    """1年分をまとめて残す。数え直すと、新しい方になる。"""
    with transaction(database) as cursor:
        cursor.executemany(
            "INSERT INTO past_games (game_id, game_date, home, visitor, place, "
            "home_runs, visitor_runs, winner, loser) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (game_id) DO UPDATE SET home_runs = excluded.home_runs, "
            "visitor_runs = excluded.visitor_runs, place = excluded.place, "
            "winner = excluded.winner, loser = excluded.loser",
            [astuple(x) for x in season.games],
        )
        cursor.executemany(
            "INSERT INTO pitcher_years (season, team, name, sure) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (season, team, name) DO UPDATE SET sure = excluded.sure",
            [astuple(x) for x in season.years],
        )


def load_ledger(database: Database) -> Ledger:
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT game_id, game_date, home, visitor, place, home_runs, visitor_runs, "
            "winner, loser FROM past_games ORDER BY game_id"
        )
        games = cursor.fetchall()
        cursor.execute(
            "SELECT season, team, name, sure FROM pitcher_years ORDER BY season, team, name"
        )
        years = cursor.fetchall()
    return Ledger(
        tuple(_game(row) for row in games),
        tuple(
            PitcherYear(int(str(season)), str(team), str(name), bool(sure))
            for season, team, name, sure in years
        ),
    )


def _game(row: Sequence[object]) -> PastGame:
    game_id, day, home, visitor, place, home_runs, visitor_runs, winner, loser = row
    return PastGame(
        str(game_id),
        date.fromisoformat(str(day)),
        str(home),
        str(visitor),
        str(place),
        int(str(home_runs)),
        int(str(visitor_runs)),
        str(winner),
        str(loser),
    )
