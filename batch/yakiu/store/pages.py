# 仕様: PRC-pitches, PRC-stop
# 設計: DAT-pages
"""取得元のページを、いつ読み、何が読めたか。同じページを2回読まず、1日の枚数を数えるために残す。"""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from yakiu.domain.source import Source
from yakiu.store.database import Database, transaction


class State(StrEnum):
    """ページを読んだ結果。"""

    # 取りに行く前に残す。このまま残っていれば、途中で打ち切られた
    READING = "reading"
    READ = "read"
    # 読めたが、NPB公式の記録と合わないので使わない
    DIFFERENT = "different"
    # 落ちていたか、決めた形と違った。その日はもう読まない
    FAILED = "failed"
    # 断られた。スイッチを入れ直すまで読まない
    REFUSED = "refused"


@dataclass(frozen=True, slots=True)
class Page:
    state: State
    found: str


def page_of(
    database: Database, source: Source, path: str, *, since: date = date.min
) -> Page | None:
    """since からあとに読んだ、いちばん新しい結果。まだ読んでいなければ空。"""
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT state, found FROM source_pages WHERE source = %s AND path = %s "
            "AND read_on >= %s ORDER BY read_on DESC LIMIT 1",
            (source.value, path, since),
        )
        rows = cursor.fetchall()
    return Page(State(str(rows[0][0])), str(rows[0][1])) if rows else None


def states_on(database: Database, source: Source, day: date) -> tuple[State, ...]:
    """その日に読んだ全部のページの結果。数が、その日の枚数になる。"""
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT state FROM source_pages WHERE source = %s AND read_on = %s",
            (source.value, day),
        )
        return tuple(State(str(x[0])) for x in cursor.fetchall())


def is_refused(database: Database, source: Source) -> bool:
    """断られたまま、まだスイッチを入れ直していないか。"""
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT path FROM source_pages WHERE source = %s AND state = %s LIMIT 1",
            (source.value, State.REFUSED.value),
        )
        return bool(cursor.fetchall())


def save_page(database: Database, source: Source, path: str, day: date, page: Page) -> None:
    """結果を残す。同じ日の同じページなら、新しい方になる。"""
    with transaction(database) as cursor:
        cursor.execute(
            "INSERT INTO source_pages (source, path, read_on, state, found) "
            "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (source, path, read_on) DO UPDATE SET "
            "state = excluded.state, found = excluded.found",
            (source.value, path, day, page.state.value, page.found),
        )


def lift_refusal(database: Database, source: Source) -> None:
    """断られた印を外す。読んだ日は残るので、断られた日のうちは、まだ読まない。"""
    with transaction(database) as cursor:
        cursor.execute(
            "UPDATE source_pages SET state = %s WHERE source = %s AND state = %s",
            (State.FAILED.value, source.value, State.REFUSED.value),
        )


def forget_found(database: Database, source: Source) -> None:
    """読み取った中身だけを消す。読んだことは残し、同じページを2回読まない。"""
    with transaction(database) as cursor:
        cursor.execute(
            "UPDATE source_pages SET found = '' WHERE source = %s AND found <> ''",
            (source.value,),
        )
