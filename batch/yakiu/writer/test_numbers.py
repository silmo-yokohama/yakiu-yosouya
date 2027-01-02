# 仕様: PRC-writing, PRC-morning
# 設計: ARC-guards
"""選手も数字も、全部架空。"""

import pytest

from yakiu.writer.numbers import unknown_numbers

FACTS = ("架空投手 直近3試合で2勝1敗、防御率2.45、打率.298", "中6日。12打数4安打。勝つ確率56%")


@pytest.mark.parametrize(
    "text",
    [
        "防御率2.45ってなんやねん",
        "防御率２．４５やぞ",
        "直近3試合で2勝1敗や",
        "打率.298",
        "2割9分8厘も打っとる",
        "ほぼ3割やん",
        "12打数で4安打",
        "中6日やし余裕やろ",
        "勝つ確率は56％や",
        "1番打者がカギ",
        "この1試合がすべて",
        "数字のない文",
    ],
)
def test_材料にある数字は通す(text: str) -> None:
    assert not unknown_numbers(text, FACTS)


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("防御率2.54やぞ", "2.54"),
        ("2敗もしとる", "2敗"),
        ("1勝しかしてへん", "1勝"),
        ("4割打っとる", "4割"),
        ("2割8分", "2割8分"),
        ("6連勝や", "6連勝"),
        ("2勝目と三連敗", "三"),
        ("56ポイント差", "56ポイント"),
        ("あと5点取れる", "5点"),
    ],
)
def test_材料にない数字と言葉の違う数字を見つける(text: str, number: str) -> None:
    assert number in unknown_numbers(text, FACTS)


def test_材料の数に言葉が付いていなければどの言葉でも通す() -> None:
    assert not unknown_numbers("3点取って勝つ", ["予想 3-1"])


def test_間の0を省いた率も読む() -> None:
    assert not unknown_numbers("3割5厘", ["打率.305"])
    assert unknown_numbers("3割5厘", ["打率.350"])


def test_これからの話では回と小さい数を書いてよい() -> None:
    text = "7回に2点取られたら終わり"
    assert not unknown_numbers(text, [], guess=True)
    assert list(unknown_numbers(text, [])) == ["7回", "2点"]
    assert unknown_numbers("13回に4点", [], guess=True)
