# 設計: DAT-migrations
import re
from pathlib import Path

import pytest

from tests.samples import MemoryDatabase
from yakiu.store.migrate import MIGRATIONS, migrate


def test_2回当てても1回分しか動かない() -> None:
    database = MemoryDatabase()
    assert migrate(database) == []
    assert database.count("SELECT COUNT(*) FROM schema_migrations") == len(
        list(MIGRATIONS.glob("*.sql"))
    )


def test_当てたあと記録の前に止まってもやり直せる() -> None:
    database = MemoryDatabase()
    database.raw.execute("DELETE FROM schema_migrations")
    assert len(migrate(database)) == len(list(MIGRATIONS.glob("*.sql")))


def test_項目を足すファイルもテストで動く(tmp_path: Path) -> None:
    database = MemoryDatabase()
    (tmp_path / "9001_add.sql").write_text(
        "ALTER TABLE games ADD COLUMN IF NOT EXISTS memo TEXT", encoding="utf-8"
    )
    assert migrate(database, tmp_path) == ["9001_add"]
    assert database.count("SELECT COUNT(memo) FROM games") == 0


def test_失敗したものは当てたことにしない(tmp_path: Path) -> None:
    database = MemoryDatabase()
    (tmp_path / "9001_bad.sql").write_text("CREATE TABLE", encoding="utf-8")
    with pytest.raises(Exception, match="incomplete"):
        migrate(database, tmp_path)
    assert database.count("SELECT COUNT(*) FROM schema_migrations WHERE name = '9001_bad'") == 0


@pytest.mark.parametrize("file", sorted(MIGRATIONS.glob("*.sql")), ids=lambda file: file.stem)
def test_1つのファイルに形を変える文は1つだけ(file: Path) -> None:
    text = file.read_text(encoding="utf-8")
    assert len(re.findall(r"^(?:CREATE|ALTER|DROP) ", text, re.MULTILINE)) == 1
    assert re.search(r"IF (?:NOT )?EXISTS", text)
    assert ";" not in text
