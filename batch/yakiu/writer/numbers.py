# 仕様: PRC-writing, PRC-morning
# 設計: ARC-guards
"""文の中の数字が、渡した材料にあるかを確かめる。"""

import re
import unicodedata
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from decimal import Decimal

# 数字の後ろに付く言葉。長いものから先に見る
_UNITS = (
    "奪三振",
    "本塁打",
    "ポイント",
    "連勝",
    "連敗",
    "打数",
    "安打",
    "打点",
    "失点",
    "試合",
    "球団",
    "勝",
    "敗",
    "分",
    "点",
    "位",
    "回",
    "番",
    "人",
    "つ",
    "本",
    "球",
    "割",
    "日",
    "月",
    "%",
)
# 数だけ合っていても、後ろの言葉が違えば別の話になるもの。右は、同じ話と見てよい言葉
_STRICT = {
    **{
        x: {x}
        for x in (
            "奪三振",
            "本塁打",
            "ポイント",
            "連勝",
            "連敗",
            "打数",
            "安打",
            "打点",
            "失点",
            "試合",
            "勝",
            "敗",
            "位",
            "%",
        )
    },
    "点": {"点", "打点", "失点"},
}
_AMOUNT = re.compile(rf"(\d+(?:\.\d+)?|\.\d+)({'|'.join(_UNITS)})?")
_WARI = re.compile(r"(?<!\d)(\d)割(?:(\d)分)?(?:(\d)厘)?")
# 漢数字の数は、材料と突き合わせられない。「一番」「三振」などの言葉は数えない
_KANJI = re.compile(
    r"[一二三四五六七八九十百]+(?=連勝|連敗|勝|敗|点|割|安打|打数|打点|本塁打|試合|奪三振|ポイント)"
)
# 材料になくても書いてよい数。数えた記録ではなく、言い回しに使うもの
_ALWAYS = {"人": 1, "つ": 1, "試合": 1, "番": 9}
# これからの話（締めと、外れるときの話）でだけ、材料になくても書いてよい数
_GUESS = {"回": 12, "点": 3, "人": 3, "つ": 3, "本": 3}


@dataclass(frozen=True, slots=True)
class Amount:
    """数と、後ろに付いた言葉。"""

    value: Decimal
    unit: str

    def __str__(self) -> str:
        return f"{self.value}{self.unit}"


def _plain(text: str) -> str:
    """全角の数字と記号を、半角にそろえる。"""
    return unicodedata.normalize("NFKC", text)


def amounts(text: str) -> tuple[Amount, ...]:
    """文に出てくる数を、出てきた順に。正負の印は見ない。"""
    return tuple(Amount(Decimal(x), unit) for x, unit in _AMOUNT.findall(_plain(text)))


def _rates(text: str) -> Iterator[tuple[str, Decimal, Decimal]]:
    """「3割1分」の形の率。書き方と、同じと見てよい幅（以上、未満）。切り捨ても四捨五入も通す。"""
    for found in _WARI.finditer(text):
        tenth, hundredth, thousandth = found.groups()
        # 「3割5厘」は、間の0を省いている
        digits = tenth + (hundredth or ("0" if thousandth else "")) + (thousandth or "")
        step = Decimal(1).scaleb(-len(digits))
        value = Decimal(digits) * step
        yield found.group(), value - step / 2, value + step


def unknown_numbers(text: str, known: Iterable[str], *, guess: bool = False) -> Sequence[str]:
    """known のどこにもない数字。空なら合っている。

    guess は、これからの話をする文。回や点の小さい数を、材料になくても書いてよい。
    """
    plain = _plain(text)
    have = [amount for one in known for amount in amounts(one)]
    values = {x.value for x in have}
    found = [x.group() for x in _KANJI.finditer(plain)]
    for written, low, high in _rates(plain):
        if not any(low <= value < high for value in values):
            found.append(written)
    return found + [
        str(amount)
        for amount in amounts(_WARI.sub("", plain))
        if not (_matches(amount, have) or _is_wording(amount, guess=guess))
    ]


def _matches(amount: Amount, have: Sequence[Amount]) -> bool:
    same = [x for x in have if x.value == amount.value]
    # 材料の側に言葉が付いていない数（スコアなど）は、どの言葉で書いてもよい
    good = _STRICT.get(amount.unit)
    return any(good is None or not x.unit or x.unit in good for x in same)


def _is_wording(amount: Amount, *, guess: bool) -> bool:
    most = max(_ALWAYS.get(amount.unit, 0), _GUESS.get(amount.unit, 0) if guess else 0)
    return 1 <= amount.value <= most and amount.value == amount.value.to_integral_value()
