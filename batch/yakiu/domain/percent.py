# 仕様: SCR-game, SCR-preseason
"""割合を、画面に出す整数の%に直す。"""

from collections.abc import Sequence

WHOLE = 100


def to_percents(shares: Sequence[float]) -> tuple[int, ...]:
    """足してちょうど100になる整数にする。切り捨てたあとの余りを、端数の大きい順に1ずつ配る。

    1つずつ四捨五入すると、足して99や101になることがあるため。端数が同じなら、前にあるほうへ配る。
    """
    total = sum(shares)
    if total <= 0 or min(shares) < 0:
        message = "割合は0以上で、合計が0より大きくなければならない"
        raise ValueError(message)
    exact = [share * WHOLE / total for share in shares]
    percents = [int(value) for value in exact]
    by_rest = sorted(range(len(exact)), key=lambda i: percents[i] - exact[i])
    for index in by_rest[: WHOLE - sum(percents)]:
        percents[index] += 1
    return tuple(percents)
