# 仕様: PRC-notes, PRC-writing
# 設計: ARC-notes, ARC-guards
"""日付、期間、軍の数と、漢数字の数の読み方。

報道の理由と因縁を受け取る所と、予想の文の数字を確かめる所が、同じ読み方をするために1か所に置く。
ずれると、受け取った期間の数が、勝ち数やスコアの裏付けに化ける。
"""

import re

# 数の後ろの言葉。長いものから先に見る
PERIOD_UNITS = ("週間", "週", "か月", "日間", "日", "月", "年", "軍")
_UNIT = "|".join(PERIOD_UNITS)
# スコアの区切りにも使う横棒。正規表現の [ ] に入れるので、半角の - を先頭に置く
SCORE_DASHES = "-−–ー"
# 横棒の幅の後ろに来てよい言葉。「3-2日ハム」「3-2軍配」のようなスコアと取り違えないもの
DASH_UNITS = ("週間", "か月", "日間")
# 「3カ月」「3ヵ月」などは、書き方が違うだけなので「か月」にそろえる
_MONTHS = re.compile(r"(?<=\d)[カヵヶケ箇](?=月)")
# 「全治2〜3週間」の幅。どちらの数にも言葉を付けないと、言葉のない数かスコアに見える。
_SPAN = re.compile(
    rf"(\d+)\s*(?:[〜~]\s*(\d+)({_UNIT})|[{SCORE_DASHES}]\s*(\d+)({'|'.join(DASH_UNITS)}))"
)
_PERIOD = re.compile(rf"(?<![\d.])\d+(?:{_UNIT})")

# 漢数字の数は、材料と突き合わせられない。「一番」「三振」「もう一回」などの言葉は数えない
KANJI_NUMBERS = re.compile(
    r"[一二三四五六七八九十百]+(?=連勝|連敗|勝|敗|点|割|安打|打数|打点|失点|得点|本塁打|試合|奪三振|ポイント|位|打席|盗塁|アウト|死(?!球|に))"
    r"|(?:[二三四五六七八九十百]|一[一二三四五六七八九十百])[一二三四五六七八九十百]*(?=回|本|人)"
)


def even_periods(text: str) -> str:
    """か月の書き方を1つにそろえ、幅を「2週間、3週間」の形に分ける。全角は、呼ぶ側で半角にしておく。"""
    return _SPAN.sub(_split, _MONTHS.sub("か", text))


def _split(found: re.Match[str]) -> str:
    first, *rest = (x for x in found.groups() if x is not None)
    last, unit = rest
    return f"{first}{unit}、{last}{unit}"


def has_only_periods(text: str) -> bool:
    """数字で書いた数が、日付、期間、軍だけか。漢数字は見ない。"""
    return not re.search(r"\d", _PERIOD.sub("", even_periods(text)))
