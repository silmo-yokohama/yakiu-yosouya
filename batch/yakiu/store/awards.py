# 仕様: PRC-backfill, PRC-materials
# 設計: DAT-awards
"""選手の表彰を書く、読む。"""

from collections.abc import Sequence
from dataclasses import astuple

from yakiu.domain.awards import Award
from yakiu.store.database import Database, transaction


def save_awards(database: Database, awards: Sequence[Award]) -> None:
    """1年分をまとめて残す。読み直すと、新しい方になる。"""
    with transaction(database) as cursor:
        cursor.executemany(
            "INSERT INTO awards (season, player_id, title, details, place) "
            "VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (season, player_id, title) DO UPDATE SET details = excluded.details, "
            "place = excluded.place",
            [astuple(x) for x in awards],
        )


def load_awards(database: Database) -> tuple[Award, ...]:
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT season, player_id, title, details, place FROM awards "
            "ORDER BY season, place, player_id, title"
        )
        rows = cursor.fetchall()
    return tuple(
        Award(int(str(x[0])), str(x[1]), str(x[2]), str(x[3]), int(str(x[4]))) for x in rows
    )
