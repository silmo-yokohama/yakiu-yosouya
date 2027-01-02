# 仕様: PRC-materials, PRC-notes, PRC-replay
# 設計: DAT-starters, DAT-moves, DAT-absences
"""予告先発と公示を書く、読む。"""

import json
from collections.abc import Iterable
from datetime import date

from yakiu.domain.game import MoveKind, RosterMove, Side, Starter
from yakiu.domain.notes import Link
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
    """first から before の前の日までの公示。抜けた理由は、before の朝までに分かった分だけ。"""
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT m.move_date, m.team, m.kind, m.player_id, m.name, m.position, a.fact, a.links "
            "FROM roster_moves m LEFT JOIN absence_reasons a ON m.kind = %s "
            "AND a.player_id = m.player_id AND a.removed_on = m.move_date AND a.found_on <= %s "
            "WHERE m.move_date >= %s AND m.move_date < %s "
            "ORDER BY m.move_date, m.team, m.kind, m.player_id",
            (MoveKind.REMOVED.value, before, first, before),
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
                reason="" if row[6] is None else str(row[6]),
                links=() if row[7] is None else _links(str(row[7])),
            )
        )
    return tuple(moves)


def _links(text: str) -> tuple[Link, ...]:
    return tuple(Link(x["name"], x["url"], x["site"]) for x in json.loads(text))
