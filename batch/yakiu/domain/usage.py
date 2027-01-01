# 仕様: PRC-budget
# 設計: ARC-guards
"""使ったデータベースの量から、更新を止めるかを決める。"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

# 毎月の無料の量。アカウントで1つと読む（docs/operations/environments.md の「お金」）
FREE_DPU = 100_000.0
FREE_STORAGE_BYTES = 1_000_000_000.0
# 本番と検証環境を足した量が、無料の量のこの割合を超えたら止める
SHARED_SHARE = 0.7
# 検証環境は、ひとりでこの割合を使ったところで止まる
STAGING_SHARE = 0.2


class Place(StrEnum):
    STAGING = "stg"
    PRODUCTION = "prod"


@dataclass(frozen=True, slots=True)
class Usage:
    """その月に使った量。"""

    dpu: float
    storage_bytes: float


def reasons_to_stop(here: Place, used: Mapping[Place, Usage], *, share: float = 1) -> Sequence[str]:
    """止める理由。空なら動かしてよい。

    share は、止める線を下げて仕掛けを試すときに渡す。1より大きくしても、線は上がらない。
    """
    line = min(share, 1)
    totals = (
        ("処理の量", sum(x.dpu for x in used.values()), FREE_DPU),
        ("置いてある量", sum(x.storage_bytes for x in used.values()), FREE_STORAGE_BYTES),
    )
    reasons = [
        f"データベースの{name}が、本番と検証環境を足して無料の量の{total / free:.0%}になった"
        for name, total, free in totals
        if total > free * SHARED_SHARE * line
    ]
    if here is Place.STAGING:
        mine = used[here]
        own = (
            ("処理の量", mine.dpu, FREE_DPU),
            ("置いてある量", mine.storage_bytes, FREE_STORAGE_BYTES),
        )
        reasons += [
            f"検証環境のデータベースの{name}が、無料の量の{amount / free:.0%}になった"
            for name, amount, free in own
            if amount >= free * STAGING_SHARE * line
        ]
    return reasons
