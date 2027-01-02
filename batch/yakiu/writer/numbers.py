# 仕様: PRC-writing, PRC-morning
# 設計: ARC-guards
"""文の中の数字が、渡した材料にあるかを確かめる。"""

import re
import unicodedata
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from decimal import Decimal

from yakiu.domain.periods import PERIOD_UNITS, SCORE_DASHES, even_periods

# 数字の後ろに付く言葉。長いものから先に見る
_UNITS = (
    # 投球回の端数。「3分の2」の2を、ほかの数の裏付けに使わせない
    *("分の1", "分の2"),
    *("奪三振", "本塁打", "ポイント", "連勝", "連敗", "打数", "安打", "打点", "失点", "得点"),
    *("試合", "球団", "打席", "盗塁", "失策", "四球", "死球", "ゲーム", "ラン"),
    # けがの期間と所属。離脱の理由に入る数を、ほかの数の裏付けに使わせない
    *PERIOD_UNITS,
    *("勝", "敗", "分", "点", "位", "回", "番", "人", "者", "つ", "本", "球", "割"),
    *("死", "アウト", "歳", "桁", "%"),
)
# 後ろの言葉が違っても、同じ話と見てよいもの。ほかは、数が合っていても言葉が違えば別の話と見る
_SAME = {
    "点": {"点", "打点", "失点", "得点"},
    "得点": {"点", "得点"},
    "本": {"本", "本塁打", "安打"},
    "アウト": {"アウト", "死"},
}
_AMOUNT = re.compile(rf"([+±−-]?)(\d+(?:\.\d+)?|\.\d+)({'|'.join(_UNITS)})?")
# 数字を使わないアウトの数え方
_OUTS = (
    (re.compile(r"無死(?!球)|ノーアウト"), "0死"),
    (re.compile("ワンアウト"), "1死"),
    (re.compile("ツーアウト"), "2死"),
)
_COMMA = re.compile(r"(?<=\d),(?=\d{3})")
# スコア。ホームの得点を先に書く決まりなので、並びまで比べる
_SCORE = re.compile(rf"(\d+)\s*[{SCORE_DASHES}対]\s*(\d+)")
_WARI = re.compile(r"(?<!\d)(\d)割(?:(\d)分)?(?:(\d)厘)?")
# 「2点台」は、2以上3未満のどの数でもよい
_RANGE = re.compile(r"(\d+)点台")
# 漢数字の数は、材料と突き合わせられない。「一番」「三振」「もう一回」などの言葉は数えない
_KANJI = re.compile(
    r"[一二三四五六七八九十百]+(?=連勝|連敗|勝|敗|点|割|安打|打数|打点|失点|得点|本塁打|試合|奪三振|ポイント|位|打席|盗塁|アウト|死(?!球|に))"
    r"|(?:[二三四五六七八九十百]|一[一二三四五六七八九十百])[一二三四五六七八九十百]*(?=回|本|人)"
)
# 材料になくても書いてよい数。数えた記録ではなく、言い回しに使うもの
_ALWAYS = {"人": 1, "つ": 1, "試合": 1, "番": 9, "桁": 2, "ラン": 3}
# これからの話（締めと、外れるときの話）でだけ、材料になくても書いてよい数
_GUESS = {"回": 12, "点": 3, "人": 3, "つ": 3, "本": 3}


@dataclass(frozen=True, slots=True)
class Amount:
    """数と、後ろに付いた言葉。sign は、前に付いた＋、−、±。なければ空。"""

    value: Decimal
    unit: str
    sign: str = ""

    def __str__(self) -> str:
        return f"{self.sign}{self.value}{self.unit}"


def _plain(text: str) -> str:
    """全角の数字と記号を半角にそろえ、期間の幅を2つの数に分け、「無死」なども数にする。"""
    plain = _COMMA.sub("", even_periods(unicodedata.normalize("NFKC", text)))
    for pattern, outs in _OUTS:
        plain = pattern.sub(outs, plain)
    return plain


def amounts(text: str) -> tuple[Amount, ...]:
    """文に出てくる数を、出てきた順に。"""
    return tuple(
        Amount(Decimal(x), unit, sign.replace("−", "-"))
        for sign, x, unit in _AMOUNT.findall(_plain(text))
    )


def _rates(text: str) -> Iterator[tuple[str, Decimal, Decimal]]:
    """「3割1分」の形の率。書き方と、同じと見てよい幅（以上、未満）。切り捨ても四捨五入も通す。"""
    for found in _WARI.finditer(text):
        tenth, hundredth, thousandth = found.groups()
        # 「3割5厘」は、間の0を省いている
        digits = tenth + (hundredth or ("0" if thousandth else "")) + (thousandth or "")
        step = Decimal(1).scaleb(-len(digits))
        value = Decimal(digits) * step
        yield found.group(), value - step / 2, value + step


def _scores(text: str) -> set[tuple[int, int]]:
    return {(int(home), int(visitor)) for home, visitor in _SCORE.findall(text)}


def _shares(text: str) -> Iterator[Decimal]:
    """材料にある率。.298 と、2割9分8厘と、54% を、同じ0から1の数にそろえる。"""
    for amount in amounts(_WARI.sub("", text)):
        yield amount.value / 100 if amount.unit == "%" else amount.value
    for tenth, hundredth, thousandth in _WARI.findall(text):
        yield Decimal(f"0.{tenth}{hundredth or 0}{thousandth or 0}")


def unknown_numbers(text: str, known: Iterable[str], *, guess: bool = False) -> Sequence[str]:
    """known のどこにもない数字。空なら合っている。

    guess は、これからの話をする文。回や点の小さい数を、材料になくても書いてよい。
    """
    plain = _plain(text)
    sources = [_plain(one) for one in known]
    scores = {score for one in sources for score in _scores(one)}
    have = [amount for one in sources for amount in amounts(_SCORE.sub(" ", one))]
    shares = [share for one in sources for share in _shares(one)]
    found = [x.group() for x in _KANJI.finditer(plain)]
    found += [f"{home}-{visitor}" for home, visitor in sorted(_scores(plain) - scores)]
    found += [
        written
        for written, low, high in _rates(plain)
        if not any(low <= share < high for share in shares)
    ]
    found += [
        x.group()
        for x in _RANGE.finditer(plain)
        if not any(not y.unit and int(x[1]) <= y.value < int(x[1]) + 1 for y in have)
    ]
    rest = _RANGE.sub(" ", _WARI.sub(" ", _SCORE.sub(" ", plain)))
    return found + [
        str(amount)
        for amount in amounts(rest)
        if not (_matches(amount, have) or _is_wording(amount, guess=guess))
    ]


def _matches(amount: Amount, have: Sequence[Amount]) -> bool:
    """材料か文の、どちらかの数に言葉が付いていなければ、数だけを比べる。"""
    good = _SAME.get(amount.unit, {amount.unit})
    return any(
        x.value == amount.value
        # 印がどちらかにだけあるときは、「12点の差」のように書いたとみなす
        and (not x.sign or not amount.sign or x.sign == amount.sign)
        and (not amount.unit or x.unit in good or (not x.unit and _is_plain_count(x)))
        for x in have
    )


def _is_plain_count(amount: Amount) -> bool:
    """「得点4」の形の、言葉のない整数。3.00 のような率を「3勝」と書き替えさせない。"""
    return amount.value.as_tuple().exponent == 0


def _is_wording(amount: Amount, *, guess: bool) -> bool:
    most = max(_ALWAYS.get(amount.unit, 0), _GUESS.get(amount.unit, 0) if guess else 0)
    least = 0 if guess and amount.unit == "点" else 1
    return least <= amount.value <= most and amount.value == amount.value.to_integral_value()
