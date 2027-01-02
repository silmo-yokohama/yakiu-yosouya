# 仕様: PRC-notes
# 設計: DAT-absences, DAT-kpts
"""離脱の理由と KPT を書く、読む。"""

import json
from collections.abc import Mapping
from dataclasses import asdict
from datetime import date

from yakiu.domain.game import RosterMove
from yakiu.domain.lineup import still_out
from yakiu.domain.notes import Absence, Kpt
from yakiu.store.database import Database, day_of, transaction
from yakiu.store.notices import moves_between


def save_absence(database: Database, one: Absence, removed_on: date, found_on: date) -> None:
    """理由を残す。もう分かっている理由は書き換えない。"""
    links = json.dumps([asdict(x) for x in one.links], ensure_ascii=False)
    with transaction(database) as cursor:
        cursor.execute(
            "INSERT INTO absence_reasons (player_id, removed_on, found_on, fact, links) "
            "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (player_id, removed_on) DO NOTHING",
            (one.player_id, removed_on, found_on, one.fact, links),
        )


def unexplained(database: Database, first: date, before: date) -> tuple[RosterMove, ...]:
    """first から before の前の日までに抜けたままで、理由がまだ分からない選手。新しい順。"""
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT player_id, removed_on FROM absence_reasons WHERE removed_on >= %s", (first,)
        )
        known = {(str(x[0]), str(x[1])) for x in cursor.fetchall()}
    gone = [
        x
        for x in still_out(moves_between(database, first, before))
        if (x.player_id, x.move_date.isoformat()) not in known
    ]
    return tuple(sorted(gone, key=lambda x: x.move_date, reverse=True))


def save_kpt(database: Database, one: Kpt, game_date: date, written_on: date) -> None:
    """反省を残す。書き直すと、新しい方になる。"""
    body = {x: y for x, y in asdict(one).items() if x != "game_id"}
    with transaction(database) as cursor:
        cursor.execute(
            "INSERT INTO kpts (game_id, game_date, written_on, body) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (game_id) DO UPDATE SET written_on = excluded.written_on, "
            "body = excluded.body",
            (one.game_id, game_date, written_on, json.dumps(body, ensure_ascii=False)),
        )


def without_kpt(database: Database) -> Mapping[str, date]:
    """採点が済み、KPT がまだない試合の日。試合の番号から引く。"""
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT r.game_id, r.game_date FROM reviews r LEFT JOIN kpts k "
            "ON k.game_id = r.game_id WHERE k.game_id IS NULL"
        )
        return {str(x[0]): day_of(x[1]) for x in cursor.fetchall()}
