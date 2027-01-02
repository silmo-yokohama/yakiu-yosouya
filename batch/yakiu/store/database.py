# 設計: ARC-services
"""データベースとのやりとりの形。Python の決まった形（DB-API）だけを使い、つなぐ部品を選ばない。"""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import date
from typing import Protocol

type Value = object
type Row = Sequence[Value]


class Cursor(Protocol):
    def execute(self, query: str, params: Sequence[Value] = ..., /) -> object: ...
    def executemany(self, query: str, params: Sequence[Sequence[Value]], /) -> object: ...
    def fetchall(self) -> Sequence[Row]: ...


class Database(Protocol):
    def cursor(self) -> Cursor: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...


@contextmanager
def transaction(database: Database) -> Iterator[Cursor]:
    """途中で失敗したら、その中の書き込みを全部なかったことにする。"""
    try:
        yield database.cursor()
    except BaseException:
        database.rollback()
        raise
    database.commit()


def day_of(value: object) -> date:
    """日付の列の値。ほかの型が来たら、直さずに止める。"""
    if not isinstance(value, date):
        message = "データベースの、日付のはずの項目が日付ではない"
        raise TypeError(message)
    return value
