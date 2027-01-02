# 仕様: PRC-budget
# 設計: ARC-guards
"""本物のデータベースと Claude API へつなぐ道が、使った量を確かめる入口の1つだけかの検査。"""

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


def _is_relative(source: str) -> bool:
    """相対の取り込みがあるか。元の長い名前が読み取れず、下の検査をすり抜ける。"""
    return any(
        isinstance(node, ast.ImportFrom) and node.level > 0 for node in ast.walk(ast.parse(source))
    )


def test_入口の検査をすり抜ける相対の取り込みがない() -> None:
    # test_layers.py は層の中だけを見るので、直下の __init__.py も含めてここで見る
    found = [
        file.relative_to(ROOT).as_posix()
        for file in ROOT.rglob("*.py")
        if _is_relative(file.read_text(encoding="utf-8"))
    ]
    assert found == []


@pytest.mark.parametrize(
    "source",
    ["from .writer.claude import connect", "from . import claude", "from ..store import connect"],
)
def test_相対の取り込みを見つける(source: str) -> None:
    assert _is_relative(source)
    assert not _is_relative("from yakiu.writer.claude import connect")


def _full_names(tree: ast.Module) -> dict[str, str]:
    """取り込んだ名前から、元の長い名前を引く表。"""
    found: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                head = alias.name.split(".")[0]
                found[alias.asname or head] = alias.name if alias.asname else head
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                found[alias.asname or alias.name] = f"{node.module}.{alias.name}"
    return found


def _full_name(node: ast.AST, names: dict[str, str]) -> str:
    if isinstance(node, ast.Attribute):
        return f"{_full_name(node.value, names)}.{node.attr}"
    return names.get(node.id, "") if isinstance(node, ast.Name) else ""


def _opens_claude(source: str) -> bool:
    """claude.connect を使うか、anthropic の部品を組み立てているか。型や check だけなら数えない。"""
    tree = ast.parse(source)
    names = _full_names(tree)
    # 呼ばずに渡すだけでも、渡した先で呼べる
    used = {_full_name(node, names) for node in ast.walk(tree)} | set(names.values())
    called = {_full_name(node.func, names) for node in ast.walk(tree) if isinstance(node, ast.Call)}
    return "yakiu.writer.claude.connect" in used or any(
        name.startswith("anthropic.") for name in called
    )


def test_Claude_APIにつなぐのは入口の組み立てだけ() -> None:
    users = {
        file.relative_to(ROOT).as_posix()
        for file in ROOT.rglob("*.py")
        if not file.name.startswith("test_") and _opens_claude(file.read_text(encoding="utf-8"))
    }
    assert users == {"jobs/handler.py", "writer/claude.py"}


@pytest.mark.parametrize(
    "source",
    [
        "from yakiu.writer import claude\nclaude.connect(sts, ids)",
        "from yakiu.writer import claude as ai\nopen_ai = ai.connect",
        "from yakiu.writer.claude import connect",
        "from yakiu.writer.claude import connect as go\ngo(sts, ids)",
        "import yakiu.writer.claude\nyakiu.writer.claude.connect(sts, ids)",
        "from anthropic import Anthropic\nAnthropic()",
        "import anthropic\nanthropic.Anthropic()",
        "import anthropic as a\na.AsyncAnthropic()",
        "from anthropic import WorkloadIdentityCredentials as W\nW()",
    ],
)
def test_どの書き方でClaude_APIにつないでも見つける(source: str) -> None:
    assert _opens_claude(source)


@pytest.mark.parametrize(
    "source",
    [
        "from anthropic import Anthropic\ndef f(x: Anthropic) -> None: ...",
        "from yakiu.writer.claude import check\ncheck(client)",
        "from yakiu.store.connect import connect\nconnect(x)",
    ],
)
def test_つながない使い方は数えない(source: str) -> None:
    assert not _opens_claude(source)
