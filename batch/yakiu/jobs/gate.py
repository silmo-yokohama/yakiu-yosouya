# 仕様: PRC-budget
# 設計: ARC-guards
"""本物のデータベースへの、ただ1つの入口。つなぐ前と、AI を呼ぶ前に、使った量を確かめる。"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from yakiu.domain.usage import Place, Usage, reasons_to_stop
from yakiu.store.database import Database


class OverBudgetError(RuntimeError):
    """使った量が線を超えた。更新をしない。"""


@dataclass(frozen=True, slots=True)
class Gate:
    """AWS で動く仕事は、どれもここからデータベースを受け取る。"""

    here: Place
    # 本番と検証環境の、その月に使った量
    used: Callable[[], Mapping[Place, Usage]]
    connect: Callable[[], Database]
    # 止める線を下げて仕掛けを試すときだけ、1より小さくする
    share: float = 1

    def check(self) -> None:
        """線を超えていたら止める。データベースを使わずに AI を呼ぶ仕事は、先にこれを呼ぶ。"""
        reasons = reasons_to_stop(self.here, self.used(), share=self.share)
        if reasons:
            raise OverBudgetError("。".join(reasons))

    def open(self) -> Database:
        self.check()
        return self.connect()
