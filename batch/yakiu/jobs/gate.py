# 仕様: PRC-budget
# 設計: ARC-guards
"""本物のデータベースと Claude API への、ただ1つの入口。つなぐ前に、使った量を確かめる。"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING

from yakiu.domain.usage import Place, Usage, reasons_to_stop
from yakiu.store.database import Database

if TYPE_CHECKING:
    from anthropic import Anthropic


class OverBudgetError(RuntimeError):
    """使った量が線を超えた。更新をしない。"""


@dataclass(frozen=True, slots=True)
class Gate:
    """AWS で動く仕事は、どれもここからデータベースと Claude API を受け取る。"""

    here: Place
    # 本番と検証環境の、その月に使った量
    used: Callable[[], Mapping[Place, Usage]]
    connect: Callable[[], Database]
    connect_claude: "Callable[[], Anthropic]"
    # 止める線を下げて仕掛けを試すときだけ、1より小さくする
    share: float = 1

    def _check(self) -> None:
        reasons = reasons_to_stop(self.here, self.used(), share=self.share)
        if reasons:
            raise OverBudgetError("。".join(reasons))

    def open(self) -> Database:
        self._check()
        return self.connect()

    def open_claude(self) -> "Anthropic":
        self._check()
        return self.connect_claude()
