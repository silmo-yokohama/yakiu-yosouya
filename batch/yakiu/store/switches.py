# 仕様: PRC-stop
# 設計: DAT-switches, ARC-guards
"""取得元ごとの、止めるスイッチ。"""

from yakiu.domain.source import Source
from yakiu.store.database import Database, transaction


def is_enabled(database: Database, source: Source) -> bool:
    """スイッチが入っているか。行がなければ、止まっている側に倒す。"""
    with transaction(database) as cursor:
        cursor.execute("SELECT enabled FROM source_switches WHERE source = %s", (source.value,))
        rows = cursor.fetchall()
    return len(rows) == 1 and rows[0][0] is True


def switches_of(database: Database) -> dict[Source, bool]:
    """全部の取得元のスイッチ。"""
    return {x: is_enabled(database, x) for x in Source}


def set_enabled(database: Database, source: Source, *, enabled: bool) -> None:
    with transaction(database) as cursor:
        cursor.execute(
            "INSERT INTO source_switches (source, enabled) VALUES (%s, %s) "
            "ON CONFLICT (source) DO UPDATE SET enabled = excluded.enabled",
            (source.value, enabled),
        )
