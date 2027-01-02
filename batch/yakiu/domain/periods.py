# 仕様: PRC-notes, PRC-writing
# 設計: ARC-notes, ARC-guards
"""日付、期間、軍の数の読み方。

報道の理由を受け取る所と、予想の文の数字を確かめる所が、同じ読み方をするために1か所に置く。
ずれると、受け取った期間の数が、勝ち数やスコアの裏付けに化ける。
"""

import re

# 数の後ろの言葉。正規表現のまま並べ、長いものから先に見る。「3-2日本ハム」と「月曜」は日付ではない
PERIOD_UNITS = ("週間", "週", "か月", "日間", "日(?!本)", "月(?!曜)", "年", "軍")
_UNIT = "|".join(PERIOD_UNITS)
# 「3カ月」「3ヵ月」などは、書き方が違うだけなので「か月」にそろえる
_MONTHS = re.compile(r"(?<=\d)[カヵヶケ箇](?=月)")
# 「全治2〜3週間」。スコアにも、言葉のない数にも見えるので、どちらの数にも言葉を付ける
_SPAN = re.compile(rf"(\d+)\s*[-−–ー〜~]\s*(\d+)({_UNIT})")
_PERIOD = re.compile(rf"(?<![\d.])\d+(?:{_UNIT})")


def even_periods(text: str) -> str:
    """か月の書き方を1つにそろえ、幅を「2週間、3週間」の形に分ける。全角は、呼ぶ側で半角にしておく。"""
    return _SPAN.sub(r"\1\3、\2\3", _MONTHS.sub("か", text))


def has_only_periods(text: str) -> bool:
    """数字で書いた数が、日付、期間、軍だけか。漢数字は見ない。"""
    return not re.search(r"\d", _PERIOD.sub("", even_periods(text)))
