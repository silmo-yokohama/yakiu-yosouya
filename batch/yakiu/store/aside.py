# 仕様: PRC-replay
# 設計: DAT-aside, DAT-predictions, DAT-reviews, DAT-comments, DAT-kpts
"""再生で1日を書き直す間、前の文をよけておき、書けなかった分だけ元に戻す。"""

import json
from collections.abc import Iterable
from datetime import date

from yakiu.domain.usage import Place
from yakiu.store.database import Cursor, Database, Value, transaction

type _Rows = dict[str, list[Value]]

# よける表と、その項目。1つめは試合の番号かリーグ、2つめは日付
TABLES = {
    "predictions": (
        *("game_id", "game_date", "published_at", "home_runs", "visitor_runs"),
        *("theory", "opening", "body"),
    ),
    "reviews": ("game_id", "game_date", "published_at", "mark", "opening", "body"),
    "kpts": ("game_id", "game_date", "written_on", "body"),
    "league_comments": ("league", "comment_date", "body", "sources"),
}


def set_aside(database: Database, here: Place, day: date) -> None:
    """その日の予想、答え合わせ、反省、一言をよけて、書き直せるようにする。本番では使わない。"""
    if here is Place.PRODUCTION:
        message = "公開した予想は消さない"
        raise PermissionError(message)
    with transaction(database) as cursor:
        kept = _kept_on(cursor, day)
        for entry_id, shown in _shown_on(cursor, day).items():
            # 文のない行は、戻しても書き直しのじゃまになるだけなので、よけずに消す
            rows = {table: row for table, row in shown.items() if not _is_bare(table, row)}
            # 前の書き直しが途中で止まっていたら、文の多い方を残す
            if rows and _texts(rows) >= _texts(kept.get(entry_id, {})):
                _drop(cursor, entry_id, day)
                cursor.execute(
                    "INSERT INTO set_aside (entry_id, day, body) VALUES (%s, %s, %s)",
                    (entry_id, day, json.dumps(rows, default=_plain, ensure_ascii=False)),
                )
            _clear(cursor, entry_id, day)


def put_back(database: Database, day: date, missing: Iterable[str] = ()) -> list[str]:
    """文を書けなかった試合を、よけた方に文が多ければ元に戻し、その番号を返す。

    前の回で書けなかった試合も戻せるように、残した行を見て選ぶ。
    missing は、書けなくても行が残らないもの（リーグの一言）。
    答え合わせは予想を採点した文なので、片方だけを戻さず、試合ごとにまとめて入れ替える。
    """
    done = []
    with transaction(database) as cursor:
        kept, shown = _kept_on(cursor, day), _shown_on(cursor, day)
        failed = [x for x, rows in shown.items() if any(_is_bare(*row) for row in rows.items())]
        for entry_id in (*failed, *missing):
            rows = kept.get(entry_id, {})
            if _texts(rows) <= _texts(shown.get(entry_id, {})):
                continue
            _clear(cursor, entry_id, day)
            for table, row in rows.items():
                columns = TABLES[table]
                marks = ", ".join(["%s"] * len(columns))
                cursor.execute(
                    f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({marks})",  # noqa: S608 名前は上の一覧だけ
                    row,
                )
            _drop(cursor, entry_id, day)
            done.append(entry_id)
    return done


def _kept_on(cursor: Cursor, day: date) -> dict[str, _Rows]:
    cursor.execute("SELECT entry_id, body FROM set_aside WHERE day = %s", (day,))
    return {str(entry_id): json.loads(str(body)) for entry_id, body in cursor.fetchall()}


def _shown_on(cursor: Cursor, day: date) -> dict[str, _Rows]:
    """試合かリーグごとの、今ページに出す行。"""
    found: dict[str, _Rows] = {}
    for table, columns in TABLES.items():
        cursor.execute(
            f"SELECT {', '.join(columns)} FROM {table} WHERE {columns[1]} = %s",  # noqa: S608 名前は上の一覧だけ
            (day,),
        )
        for row in cursor.fetchall():
            found.setdefault(str(row[0]), {})[table] = list(row)
    return found


def _is_bare(table: str, row: list[Value]) -> bool:
    """材料だけの予想か、採点だけの答え合わせか。どちらも、書き出しが空で残る。"""
    columns = TABLES[table]
    return "opening" in columns and not row[columns.index("opening")]


def _texts(rows: _Rows) -> int:
    """ページに出す文の数。反省はページに出さないので数えない。"""
    return sum(table != "kpts" and not _is_bare(table, row) for table, row in rows.items())


def _clear(cursor: Cursor, entry_id: str, day: date) -> None:
    for table, (key, on, *_) in TABLES.items():
        cursor.execute(
            f"DELETE FROM {table} WHERE {key} = %s AND {on} = %s",  # noqa: S608 名前は上の一覧だけ
            (entry_id, day),
        )


def _drop(cursor: Cursor, entry_id: str, day: date) -> None:
    cursor.execute("DELETE FROM set_aside WHERE entry_id = %s AND day = %s", (entry_id, day))


def _plain(value: object) -> str:
    """日付と時刻を、そのまま入れ直せる文字にする。"""
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError
