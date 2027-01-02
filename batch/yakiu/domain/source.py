# 仕様: PRC-stop, OVW-promises
"""数字の取得元。止めるスイッチと、文に付ける印で使う。"""

from enum import StrEnum


class Source(StrEnum):
    NPB = "npb"
    BASEMENT = "basement"
    # 1球ごとの記録だけの補い。計算と答え合わせには使わない（PRC-pitches）
    SPORTSNAVI = "sportsnavi"
