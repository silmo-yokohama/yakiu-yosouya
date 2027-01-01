# 仕様: PRC-preseason
import pytest

from yakiu.domain.percent import to_percents


def test_四捨五入で合わない割合も合計がちょうど100になる() -> None:
    assert to_percents([1, 1, 1]) == (34, 33, 33)
    assert sum(to_percents([5, 5, 5, 5, 5, 5])) == 100


def test_余りの大きいものから1を足す() -> None:
    assert to_percents([0.104, 0.208, 0.688]) == (10, 21, 69)


def test_0の項目は0のままにする() -> None:
    assert to_percents([0, 3, 0]) == (0, 100, 0)


@pytest.mark.parametrize("weights", [[0, 0], [-1, 2], []])
def test_割合にできない数は止まる(weights: list[float]) -> None:
    with pytest.raises(ValueError, match="割合"):
        to_percents(weights)
