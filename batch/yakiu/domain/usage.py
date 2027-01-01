# 仕様: PRC-budget
# 設計: ARC-guards
"""使ったデータベースの量から、更新を止めるかを決める。"""

from collections.abc import Callable, Mapping, Sequence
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


# 止めるかを見る量。名前、取り出し方、無料の量
_MEASURES: Sequence[tuple[str, Callable[[Usage], float], float]] = (
    ("処理の量", lambda x: x.dpu, FREE_DPU),
    ("置いてある量", lambda x: x.storage_bytes, FREE_STORAGE_BYTES),
)


def reasons_to_stop(here: Place, used: Mapping[Place, Usage], *, share: float = 1) -> Sequence[str]:
    """止める理由。空なら動かしてよい。

    share は、止める線を下げて仕掛けを試すときに渡す。1より大きくしても、線は上がらない。
    """
    if not share >= 0:  # 数でない値（NaN）は、どう比べても偽になり、線が消える
        message = "share には0以上の数を渡す"
        raise ValueError(message)
    line = min(share, 1)
    reasons = []
    for name, amount_of, free in _MEASURES:
        total = sum(amount_of(x) for x in used.values())
        if total > free * SHARED_SHARE * line:
            percent = f"{total / free:.0%}"
            reasons.append(f"データベースの{name}が、両方の環境を足して無料の量の{percent}になった")
        mine = amount_of(used[here])
        if here is Place.STAGING and mine >= free * STAGING_SHARE * line:
            reasons.append(f"検証環境のデータベースの{name}が、無料の量の{mine / free:.0%}になった")
    return reasons
