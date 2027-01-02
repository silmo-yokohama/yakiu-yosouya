# 仕様: PRC-pitches
import pytest

from yakiu.sources.robots import is_allowed, rules_of

TEXT = """
# 架空の見本
User-agent: ExampleBot
Disallow: /

User-agent: *
User-agent: OtherBot
Disallow: /private/
Disallow: /*?index=
Allow: /private/open   # ここだけは読んでよい
Disallow: /end$
Disallow:

Sitemap: https://example.com/sitemap.xml
"""


@pytest.mark.parametrize(
    ("path", "allowed"),
    [
        ("/", True),
        ("/private/a", False),
        ("/private/open/a", True),
        ("/game/1/score?index=01", False),
        ("/game/1/score", True),
        ("/end", False),
        ("/ending", True),
    ],
)
def test_名乗らない読み手に向けた決まりの長く合うほうに従う(path: str, *, allowed: bool) -> None:
    assert is_allowed(rules_of(TEXT), path) is allowed


def test_決まりがなければ読んでよい() -> None:
    assert is_allowed(rules_of(""), "/a")
    assert is_allowed(rules_of("User-agent: ExampleBot\nDisallow: /"), "/a")


def test_全部を断っていれば読まない() -> None:
    assert not is_allowed(rules_of("User-Agent: *\nDisallow: /"), "/npb/schedule/?date=2031-05-03")


def test_長さが同じなら読んでよいほうを取る() -> None:
    assert is_allowed(rules_of("User-agent: *\nDisallow: /a\nAllow: /a"), "/a")
