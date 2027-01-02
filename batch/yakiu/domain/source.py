# 仕様: PRC-stop, OVW-promises
"""数字の取得元。止めるスイッチと、文に付ける印で使う。"""

from enum import StrEnum


class Source(StrEnum):
    NPB = "npb"
    BASEMENT = "basement"
