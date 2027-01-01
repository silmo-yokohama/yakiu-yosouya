# 仕様: PRC-pick
import pytest

from yakiu.domain.estimate import Material
from yakiu.domain.game import Side
from yakiu.domain.odds import Chance
from yakiu.domain.pick import (
    Basis,
    Pick,
    Swing,
    is_reversed,
    may_reverse,
    pick_problems,
    swing_guide,
    swings_of,
)
from yakiu.domain.scoring import Score

CLOSE = Chance(53, 44, 3)
VISITOR_WIN = Score(2, 3)
EDGES = {
    Material.MATCHUP: Side.VISITOR,
    Material.FORM: Side.VISITOR,
    Material.JINX: Side.HOME,
    Material.TEAM: Side.VISITOR,
}


def reverse(*used: Material, reason: str = "相性と調子") -> Pick:
    return Pick(VISITOR_WIN, reason, frozenset(used))


@pytest.mark.parametrize(
    ("chance", "expected"),
    [(Chance(53, 44, 3), True), (Chance(53, 43, 4), False), (Chance(43, 53, 4), False)],
)
def test_差が10ポイント未満の試合だけ逆にしてよい(chance: Chance, expected: bool) -> None:  # noqa: FBT001 表の値のため
    assert may_reverse(chance) is expected


def test_計算どおりの予想は理由がなくてもよい() -> None:
    assert pick_problems(Pick(Score(3, 2)), CLOSE, EDGES) == ()


def test_同じチームに有利な材料が2つあれば逆にできる() -> None:
    assert pick_problems(reverse(Material.MATCHUP, Material.FORM), CLOSE, EDGES) == ()


def test_ちょうど10ポイントなら材料があっても逆にできない() -> None:
    pick = reverse(Material.MATCHUP, Material.FORM)
    (problem,) = pick_problems(pick, Chance(53, 43, 4), EDGES)
    assert "10ポイント" in problem


@pytest.mark.parametrize(
    "used",
    [
        (),
        (Material.MATCHUP,),
        # 計算で勝つと出たほうに有利な材料は使えない
        (Material.MATCHUP, Material.JINX),
        (Material.MATCHUP, Material.FORM, Material.JINX),
        # どちらにも有利でない材料は使えない
        (Material.MATCHUP, Material.BULLPEN),
        # 点数に入れた材料は、逆にする理由に使えない
        (Material.MATCHUP, Material.TEAM),
    ],
)
def test_有利な材料が2つそろわなければ逆にできない(used: tuple[Material, ...]) -> None:
    (problem,) = pick_problems(reverse(*used), CLOSE, EDGES)
    assert "2つ以上" in problem


def test_計算と違う予想には理由が要る() -> None:
    pick = reverse(Material.MATCHUP, Material.FORM, reason=" ")
    assert pick_problems(pick, CLOSE, EDGES) == ("計算と違う勝敗にした理由がない",)
    assert pick_problems(Pick(Score(2, 2)), CLOSE, EDGES) == ("計算と違う勝敗にした理由がない",)
    assert pick_problems(Pick(Score(2, 2), "投手戦"), CLOSE, EDGES) == ()


def test_勝つ確率が同じ試合はどちらを選んでも逆ではない() -> None:
    even = Chance(48, 48, 4)
    assert not is_reversed(Score(3, 2), even)
    assert not is_reversed(Score(2, 3), even)
    for score in (Score(3, 2), Score(2, 3), Score(2, 2)):
        assert pick_problems(Pick(score), even, EDGES) == ()


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        (Score(4, 1), set()),
        (Score(5, 1), {Swing.BIG_MARGIN}),
        (Score(1, 0), {Swing.SHUTOUT}),
        (Score(9, 8), set()),
        (Score(8, 10), {Swing.MANY_RUNS}),
        (Score(0, 10), {Swing.SHUTOUT, Swing.MANY_RUNS, Swing.BIG_MARGIN}),
    ],
)
def test_振ったスコアを見分ける(score: Score, expected: set[Swing]) -> None:
    assert swings_of(score) == expected


def test_振るには理由とシーズンを通した根拠が要る() -> None:
    swung = Score(6, 1)
    good = Pick(swung, "打線の差", basis=frozenset({Basis.ATTACK, Basis.RECENT_ATTACK}))
    assert pick_problems(good, CLOSE, EDGES) == ()
    recent = Pick(swung, "絶好調", basis=frozenset({Basis.RECENT_ATTACK}))
    (problem,) = pick_problems(recent, CLOSE, EDGES)
    assert "根拠" in problem
    assert len(pick_problems(Pick(swung), CLOSE, EDGES)) == 2


def test_目安は試合の数に割合を掛ける() -> None:
    guide = swing_guide(6)
    assert guide[Swing.SHUTOUT] == pytest.approx(1.2)
    assert guide[Swing.MANY_RUNS] == pytest.approx(0.51)
    assert guide[Swing.BIG_MARGIN] == pytest.approx(1.98)
    assert set(swing_guide(0).values()) == {0}


def test_引き分けも差が10ポイント未満の試合だけ() -> None:
    draw = Pick(Score(2, 2), "投手戦")
    assert pick_problems(draw, Chance(53, 44, 3), EDGES) == ()
    (problem,) = pick_problems(draw, Chance(53, 43, 4), EDGES)
    assert "引き分け" in problem
