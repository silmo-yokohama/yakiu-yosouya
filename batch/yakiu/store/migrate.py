# 設計: DAT-migrations
"""データの形を、migrations のファイルの順に当てる。"""

from collections.abc import Sequence
from pathlib import Path

from yakiu.store.database import Database, transaction

MIGRATIONS = Path(__file__).parents[2] / "migrations"
_LEDGER = "CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY)"


def migrate(database: Database, folder: Path = MIGRATIONS) -> Sequence[str]:
    """まだ当てていないものだけを当て、その名前を返す。

    Aurora DSQL は、形を変える文を1回のまとまりに1つしか入れられず、書き込みとも混ぜられない。
    当てたあと記録の前に止まっても、もう一度当てられるように、文の側を IF NOT EXISTS の形で書く。
    """
    with transaction(database) as cursor:
        cursor.execute(_LEDGER)
    with transaction(database) as cursor:
        cursor.execute("SELECT name FROM schema_migrations")
        done = {row[0] for row in cursor.fetchall()}
    applied = []
    for file in sorted(folder.glob("*.sql")):
        if file.stem in done:
            continue
        with transaction(database) as cursor:
            cursor.execute(file.read_text(encoding="utf-8"))
        with transaction(database) as cursor:
            cursor.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (file.stem,))
        applied.append(file.stem)
    return applied
