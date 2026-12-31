# 仕様: PRC-materials, PRC-replay
# 設計: DAT-starters, DAT-moves
"""予告先発と公示を書く、読む。"""

from collections.abc import Iterable
from datetime import date

from yakiu.domain.game import MoveKind, RosterMove, Side, Starter
from yakiu.store.database import Database, transaction


def save_starters(database: Database, starters: Iterable[Starter]) -> None:
    with transaction(database) as cursor:
        for starter in starters:
            cursor.execute(
                "INSERT INTO starters (game_id, side, name, player_id) VALUES (%s, %s, %s, %s) "
                "ON CONFLICT (game_id, side) DO UPDATE SET name = excluded.name, "
                "player_id = excluded.player_id",
                (starter.game_id, starter.side.value, starter.name, starter.player_id),
            )


def starters_on(database: Database, day: date) -> tuple[Starter, ...]:
    """その日の試合の予告先発。"""
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT s.game_id, s.side, s.name, s.player_id FROM starters s "
            "JOIN games g ON g.game_id = s.game_id WHERE g.game_date = %s "
            "ORDER BY s.game_id, s.side",
            (day,),
        )
        rows = cursor.fetchall()
    return tuple(
        Starter(
            str(row[0]), Side(str(row[1])), str(row[2]), None if row[3] is None else str(row[3])
        )
        for row in rows
    )


def save_moves(database: Database, moves: Iterable[RosterMove]) -> None:
    with transaction(database) as cursor:
        for move in moves:
            cursor.execute(
                "INSERT INTO roster_moves (move_date, team, kind, player_id, name, position) "
                "VALUES (%s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (move_date, team, kind, player_id) DO UPDATE SET "
                "name = excluded.name, position = excluded.position",
                (
                    move.move_date,
                    move.team,
                    move.kind.value,
                    move.player_id,
                    move.name,
                    move.position,
                ),
            )


def moves_between(database: Database, first: date, before: date) -> tuple[RosterMove, ...]:
    """first から before の前の日までの公示。"""
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT move_date, team, kind, player_id, name, position FROM roster_moves "
            "WHERE move_date >= %s AND move_date < %s "
            "ORDER BY move_date, team, kind, player_id",
            (first, before),
        )
        rows = cursor.fetchall()
    moves = []
    for row in rows:
        if not isinstance(row[0], date):
            message = "公示の日付が日付ではない"
            raise TypeError(message)
        moves.append(
            RosterMove(
                move_date=row[0],
                team=str(row[1]),
                kind=MoveKind(str(row[2])),
                player_id=str(row[3]),
                name=str(row[4]),
                position=str(row[5]),
            )
        )
    return tuple(moves)
