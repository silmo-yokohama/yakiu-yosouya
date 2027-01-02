# 仕様: PRC-notes
# 設計: DAT-absences, DAT-kpts
"""離脱の理由と KPT を書く、読む。"""

import json
from dataclasses import asdict
from datetime import date

from yakiu.domain.game import MoveKind, RosterMove
from yakiu.domain.notes import Absence, Kpt
from yakiu.store.database import Database, transaction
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
    # 公示は日付の順に並ぶので、選手ごとに最後の1件が残る
    last = {x.player_id: x for x in moves_between(database, first, before)}
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT player_id, removed_on FROM absence_reasons WHERE removed_on >= %s", (first,)
        )
        known = {(str(x[0]), str(x[1])) for x in cursor.fetchall()}
    gone = [
        x
        for x in last.values()
        if x.kind is MoveKind.REMOVED and (x.player_id, x.move_date.isoformat()) not in known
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


def without_kpt(database: Database) -> frozenset[str]:
    """採点が済み、KPT がまだない試合の番号。"""
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT r.game_id FROM reviews r LEFT JOIN kpts k ON k.game_id = r.game_id "
            "WHERE k.game_id IS NULL"
        )
        return frozenset(str(x[0]) for x in cursor.fetchall())
