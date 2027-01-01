# 仕様: PRC-budget
# 設計: ARC-guards
"""本物のデータベースへつなぐ道が、使った量を確かめる入口の1つだけかの検査。"""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent / "yakiu"


def _touches(source: str) -> bool:
    """データベースにつなぐ部品か、それを包む store.connect を取り込んでいるか。"""
    names: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names += [f"{node.module}.{alias.name}" for alias in node.names]
    return any(f"{name}.".startswith(("psycopg.", "yakiu.store.connect.")) for name in names)


def test_本物のデータベースにつなぐのは入口の組み立てだけ() -> None:
    users = {
        file.relative_to(ROOT).as_posix()
        for file in ROOT.rglob("*.py")
        if not file.name.startswith("test_") and _touches(file.read_text(encoding="utf-8"))
    }
    assert users == {"jobs/handler.py", "store/connect.py"}


@pytest.mark.parametrize(
    "source",
    [
        "import psycopg",
        "from psycopg import connect",
        "from psycopg import Connection",
        "from yakiu.store import connect",
        "from yakiu.store.connect import connect",
        "import yakiu.store.connect",
    ],
)
def test_どの書き方で取り込んでも見つける(source: str) -> None:
    assert _touches(source)


def test_ほかの部品は数えない() -> None:
    assert not _touches("from yakiu.store.database import Database\nimport sqlite3")
