# 仕様: PRC-preseason
# 設計: ARC-layers
"""割合を、合計がちょうど100になる整数の%にする。"""

from collections.abc import Sequence

WHOLE = 100


def to_percents(weights: Sequence[float]) -> tuple[int, ...]:
    """切り捨てた%に、余りの大きい順に1ずつ足す。四捨五入だと、合計が99や101になるため。"""
    total = sum(weights)
    if total <= 0 or min(weights) < 0:
        message = "割合にできない数がある"
        raise ValueError(message)
    exact = [weight / total * WHOLE for weight in weights]
    floors = [int(value) for value in exact]
    by_rest = sorted(range(len(exact)), key=lambda i: floors[i] - exact[i])
    for i in by_rest[: WHOLE - sum(floors)]:
        floors[i] += 1
    return tuple(floors)
