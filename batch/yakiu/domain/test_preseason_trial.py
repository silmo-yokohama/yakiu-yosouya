# 仕様: PRC-preseason
# 架空の見本。得点、失点、勝率は、どれも作り物
import pytest

from yakiu.domain.preseason import TeamMaterial
from yakiu.domain.preseason_trial import PastLeague, compare, score


def material(runs_for: int, moves: float = 0) -> TeamMaterial:
    return TeamMaterial(runs_for, 500, moves=moves, age=0, dh=None, farm=(0.5, 0.5))


PAST = PastLeague(
    year=2031,
    materials={"t": material(520), "g": material(510, moves=8), "db": material(400, moves=-8)},
    actual=["g", "t", "db"],
    rates={"g": 0.55, "t": 0.5, "db": 0.45},
)


def test_出入りを足すと当たる年は割合を上げると当たりが増える() -> None:
    without = score([PAST], moves_share=0, age_share=0)
    full = score([PAST], moves_share=1, age_share=0)
    assert (without.champions, without.exact) == (0, 1)
    assert without.gap == pytest.approx(2 / 3)
    assert (full.champions, full.exact, full.gap) == (1, 3, 0)
    assert (full.leagues, full.teams) == (1, 3)


def test_勝ち数のずれは引き分けを除いた140試合で比べる() -> None:
    even = PastLeague(2031, {"t": material(500)}, ["t"], {"t": 0.6})
    assert score([even], moves_share=0, age_share=0).wins_gap == pytest.approx(14)


def test_割合の組を全部試す() -> None:
    assert set(compare([PAST], (0, 1))) == {(0, 0), (0, 1), (1, 0), (1, 1)}
