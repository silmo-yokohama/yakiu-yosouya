# 仕様: PRC-pitches
# 設計: ARC-services
"""robots.txt が断っている住所かを見る。

Python に付いている読み方は、途中の「*」を読めないので使わない。断られた住所を通すため。
"""

import re
from collections.abc import Iterable, Iterator

ROBOTS_PATH = "/robots.txt"
EVERYONE = "*"

# 読んでよいかと、住所の形
type Rule = tuple[bool, str]


def _lines(text: str) -> Iterator[tuple[str, str]]:
    for line in text.splitlines():
        name, colon, value = line.split("#")[0].partition(":")
        if colon:
            yield name.strip().lower(), value.strip()


def rules_of(text: str) -> tuple[Rule, ...]:
    """名前を名乗らない読み手に向けた決まり。"""
    return tuple(_rules(text))


def _rules(text: str) -> Iterator[Rule]:
    agents: set[str] = set()
    naming = False
    for name, value in _lines(text):
        if name == "user-agent":
            # 名前の行が続く間は、同じまとまりに向けたもの
            agents = {*(agents if naming else ()), value}
            naming = True
        elif name in ("allow", "disallow"):
            naming = False
            # 空の Disallow は「何も断らない」の意味
            if EVERYONE in agents and value:
                yield name == "allow", value


def _matches(shape: str, path: str) -> bool:
    body, end = (shape[:-1], "$") if shape.endswith("$") else (shape, "")
    return bool(re.match(".*".join(re.escape(x) for x in body.split("*")) + end, path))


def is_allowed(rules: Iterable[Rule], path: str) -> bool:
    """いちばん長く合う決まりに従う。長さが同じなら、読んでよいほうを取る（RFC 9309）。"""
    found = [(len(shape), allow) for allow, shape in rules if _matches(shape, path)]
    return max(found)[1] if found else True
