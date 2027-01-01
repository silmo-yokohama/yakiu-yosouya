# 仕様: SCR-game, SCR-preseason
import pytest

from yakiu.domain.percent import to_percents


@pytest.mark.parametrize(
    ("shares", "expected"),
    [
        ([0.5, 0.3, 0.2], (50, 30, 20)),
        # 1つずつ四捨五入すると99になる
        ([1, 1, 1], (34, 33, 33)),
        # 1つずつ四捨五入すると101になる
        ([0.455, 0.455, 0.09], (46, 45, 9)),
        ([1], (100,)),
        ([0, 2], (0, 100)),
    ],
)
def test_足してちょうど100にする(shares: list[float], expected: tuple[int, ...]) -> None:
    assert to_percents(shares) == expected


@pytest.mark.parametrize("shares", [[], [0, 0], [1.2, -0.2]])
def test_割合にならない数は止める(shares: list[float]) -> None:
    with pytest.raises(ValueError, match="割合"):
        to_percents(shares)
