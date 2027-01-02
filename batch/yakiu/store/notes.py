# 仕様: PRC-notes
# 設計: DAT-absences, DAT-stories, DAT-kpts
"""離脱の理由、試合の因縁、KPT を書く、読む。"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from datetime import date

from yakiu.domain.game import RosterMove
from yakiu.domain.lineup import still_out
from yakiu.domain.notes import Absence, Kpt, Link, Story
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


def save_stories(
    database: Database, game_id: str, stories: Sequence[Story], found_on: date
) -> None:
    """1試合の因縁を、渡したものに入れ替える。空なら、前の分を消す。"""
    body = [_body(one) for one in stories]
    with transaction(database) as cursor:
        if not stories:
            cursor.execute("DELETE FROM stories WHERE game_id = %s", (game_id,))
            return
        cursor.execute(
            "INSERT INTO stories (game_id, found_on, body) VALUES (%s, %s, %s) "
            "ON CONFLICT (game_id) DO UPDATE SET found_on = excluded.found_on, "
            "body = excluded.body",
            (game_id, found_on, json.dumps(body, ensure_ascii=False)),
        )


def stories_of(database: Database, game_id: str, by: date) -> tuple[Story, ...]:
    """by の朝までに調べた、1試合の因縁。なければ空。"""
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT body FROM stories WHERE game_id = %s AND found_on <= %s", (game_id, by)
        )
        rows = cursor.fetchall()
    return tuple(
        Story(game_id, x["fact"], tuple(Link(**y) for y in x["links"]))
        for row in rows
        for x in json.loads(str(row[0]))
    )


def save_kpt(database: Database, one: Kpt, game_date: date, written_on: date) -> None:
    """反省を残す。書き直すと、新しい方になる。"""
    with transaction(database) as cursor:
        cursor.execute(
            "INSERT INTO kpts (game_id, game_date, written_on, body) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (game_id) DO UPDATE SET written_on = excluded.written_on, "
            "body = excluded.body",
            (one.game_id, game_date, written_on, json.dumps(_body(one), ensure_ascii=False)),
        )


def without_kpt(database: Database) -> Mapping[str, date]:
    """採点が済み、KPT がまだない試合の日。試合の番号から引く。"""
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT r.game_id, r.game_date FROM reviews r LEFT JOIN kpts k "
            "ON k.game_id = r.game_id WHERE k.game_id IS NULL"
        )
        return {str(x[0]): day_of(x[1]) for x in cursor.fetchall()}


def _body(one: Kpt | Story) -> dict[str, object]:
    """試合の番号は行の鍵にあるので、中身には入れない。"""
    return {x: y for x, y in asdict(one).items() if x != "game_id"}
