# 設計: ARC-layers
"""Python の層の向きと、計算の層が外とやりとりしないことの検査。"""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent

# 使ってよい層。ここにない層は、フォルダを足すときに docs/design/architecture.md と一緒に足す
ALLOWED: dict[str, set[str]] = {
    "domain": set(),
    "sources": {"domain"},
    "store": {"domain"},
    "writer": {"domain"},
    "jobs": {"domain", "sources", "store", "writer"},
}
# 計算の層で使ってよい標準の部品。入力が同じなら答えが同じになるものだけを足す
PURE = {
    "__future__",
    "collections",
    "dataclasses",
    "datetime",
    "decimal",
    "enum",
    "fractions",
    "functools",
    "itertools",
    "math",
    "operator",
    "re",
    "statistics",
    "typing",
}
# 部品を取り込まずに、今の時刻や外のファイルに触れる呼び方
IMPURE_CALLS = {"now", "today", "utcnow", "open", "input", "print", "__import__", "eval", "exec"}


# 設計書の ARC-layers の表を写したもの。上の一覧を誤ってゆるめたときに気づくために、別に書く
DESIGN = [
    ("domain", ""),
    ("sources", "domain"),
    ("store", "domain"),
    ("writer", "domain"),
    ("jobs", "domain sources store writer"),
]


def _imports(source: str) -> list[str]:
    names: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            # 上のフォルダをたどる書き方は、行き先の層が読み取れないので使わせない
            names += (
                ["(相対)"]
                if node.level
                else [f"{node.module}.{alias.name}" for alias in node.names]
            )
    return names


def _impure_calls(source: str) -> list[str]:
    calls = [node.func for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Call)]
    names = [
        func.attr if isinstance(func, ast.Attribute) else func.id
        for func in calls
        if isinstance(func, ast.Attribute | ast.Name)
    ]
    return [name for name in names if name in IMPURE_CALLS]


def problems(layer: str, source: str) -> list[str]:
    """その層のコードが、使ってはいけないものを使っている所を返す。"""
    if layer not in ALLOWED:
        return [f"層の一覧にないフォルダ {layer}"]
    found: list[str] = []
    for name in _imports(source):
        head, *rest = name.split(".")
        if head == "(相対)":
            found.append("相対の import は使わない")
        elif head == "yakiu":
            target = rest[0] if rest else "(全部)"
            if target != layer and target not in ALLOWED[layer]:
                found.append(f"{layer} から {target} は使わない")
        elif layer == "domain" and head not in PURE:
            found.append(f"domain から {head} は使わない")
    if layer == "domain":
        found += [f"domain で {name}() は呼ばない" for name in _impure_calls(source)]
    return found


def test_どの層も決めた向きだけに使う() -> None:
    found = [
        f"{path.relative_to(ROOT)}: {problem}"
        for path in sorted((ROOT / "yakiu").glob("*/**/*.py"))
        if not path.name.startswith("test_")
        for problem in problems(path.relative_to(ROOT / "yakiu").parts[0], path.read_text())
    ]
    assert found == []


def test_相対の取り込みは直下とテストのファイルでも使わない() -> None:
    # test_gate.py の入口の検査は、相対の取り込みがないことを前提にしている
    found = [
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "yakiu").rglob("*.py")
        if "(相対)" in _imports(path.read_text())
    ]
    assert found == []


@pytest.mark.parametrize(
    "source",
    ["from .writer.claude import connect", "from . import claude", "from ..store import connect"],
)
def test_相対の取り込みはどの書き方でも見つける(source: str) -> None:
    assert "(相対)" in _imports(source)


def test_層の外にはファイルを置かない() -> None:
    assert [p.name for p in (ROOT / "yakiu").glob("*.py") if p.name != "__init__.py"] == []


def test_計算の層から外とやりとりする層を使うと止まる() -> None:
    assert problems("domain", "from yakiu.store import games") == ["domain から store は使わない"]
    assert problems("domain", "from yakiu import store") == ["domain から store は使わない"]


def test_計算の層から外とのやりとりと乱数を使うと止まる() -> None:
    assert problems("domain", "import urllib.request") == ["domain から urllib は使わない"]
    assert problems("domain", "from random import choice") == ["domain から random は使わない"]


def test_計算の層では一覧にない部品と今の時刻を使うと止まる() -> None:
    assert problems("domain", "import sqlite3") == ["domain から sqlite3 は使わない"]
    assert problems("domain", "import yakiu") == ["domain から (全部) は使わない"]
    now = "from datetime import datetime\nx = datetime.now()"
    assert problems("domain", now) == ["domain で now() は呼ばない"]
    assert problems("domain", "open('a')") == ["domain で open() は呼ばない"]


def test_計算の層から計算の標準の部品は使える() -> None:
    assert problems("domain", "import math\nfrom datetime import date\nx = date(2027, 3, 26)") == []


def test_使ってよい層は設計書の表と同じ() -> None:
    assert {layer: set(targets.split()) for layer, targets in DESIGN} == ALLOWED


@pytest.mark.parametrize(("layer", "targets"), DESIGN)
def test_どの層も設計書で決めた層だけを使える(layer: str, targets: str) -> None:
    for target, _ in DESIGN:
        usable = target == layer or target in targets.split()
        expected = [] if usable else [f"{layer} から {target} は使わない"]
        assert problems(layer, f"import yakiu.{target}.x") == expected


@pytest.mark.parametrize("name", sorted(IMPURE_CALLS))
def test_計算の層から外に触れる呼び方はどれも止まる(name: str) -> None:
    assert problems("domain", f"{name}()") == [f"domain で {name}() は呼ばない"]


def test_空のファイルは通る() -> None:
    assert problems("domain", "") == []


def test_入口の層はどの層も使える() -> None:
    source = "from yakiu.domain import score\nfrom yakiu.writer import claude\nimport os"
    assert problems("jobs", source) == []


def test_相対の書き方と一覧にない層は止まる() -> None:
    assert problems("jobs", "from ..store import games") == ["相対の import は使わない"]
    assert problems("misc", "") == ["層の一覧にないフォルダ misc"]
