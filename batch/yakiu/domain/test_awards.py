# 仕様: PRC-materials
# 設計: DAT-awards
from yakiu.domain.awards import Award, awards_text

AWARDS = [
    Award(2030, "1", "見本賞", "初受賞"),
    Award(2031, "1", "大きい賞", "打率 .333、2年連続2度目", place=1),
    Award(2031, "1", "小さい賞", place=2),
    Award(2031, "2", "別の人の賞"),
    Award(2032, "1", "まだ決まっていない賞"),
]


def test_前の年までの賞だけを新しい年から並べる() -> None:
    assert awards_text(AWARDS, 2032, "1") == (
        "2031年 大きい賞（打率 .333、2年連続2度目）、2031年 小さい賞、2030年 見本賞（初受賞）"
    )
    assert awards_text(AWARDS, 2030, "1") is None


def test_並べる数に上限がある() -> None:
    many = [Award(x, "1", f"賞{x}") for x in range(2020, 2030)]
    assert awards_text(many, 2030, "1") == (
        "2029年 賞2029、2028年 賞2028、2027年 賞2027、2026年 賞2026"
    )
