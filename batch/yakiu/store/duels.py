# 仕様: PRC-backfill, PRC-materials
# 設計: DAT-duels
"""投手の、相手チームごとの勝ち負けを書く、読む。"""

import json
from collections.abc import Sequence

from yakiu.domain.duels import PitcherYear
from yakiu.store.database import Database, transaction


def save_years(database: Database, years: Sequence[PitcherYear]) -> None:
    """1年分をまとめて残す。数え直すと、新しい方になる。"""
    rows = [
        (x.season, x.team, x.name, None if x.duels is None else json.dumps(dict(x.duels)))
        for x in years
    ]
    with transaction(database) as cursor:
        cursor.executemany(
            "INSERT INTO pitcher_years (season, team, name, duels) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (season, team, name) DO UPDATE SET duels = excluded.duels",
            rows,
        )


def load_years(database: Database) -> tuple[PitcherYear, ...]:
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT season, team, name, duels FROM pitcher_years ORDER BY season, team, name"
        )
        rows = cursor.fetchall()
    return tuple(
        PitcherYear(int(str(season)), str(team), str(name), _duels(body))
        for season, team, name, body in rows
    )


def _duels(body: object) -> dict[str, tuple[int, int]] | None:
    if body is None:
        return None
    return {team: (int(x[0]), int(x[1])) for team, x in json.loads(str(body)).items()}
