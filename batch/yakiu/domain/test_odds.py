# 仕様: PRC-estimate, PRC-pick, SCR-game
import pytest

from yakiu.domain.game import Side
from yakiu.domain.odds import Chance, score_odds
from yakiu.domain.pick import SWING_RATES, swings_of
from yakiu.domain.scoring import Score


def test_全部のスコアの確率を足すと1になる() -> None:
    odds = score_odds(4.2, 3.6)
    assert odds.share(lambda _: True) == pytest.approx(1)
    assert sum((odds.chance.home, odds.chance.visitor, odds.chance.draw)) == 100


def test_見込みの多いほうが勝ちやすい() -> None:
    assert score_odds(4.5, 3.5).chance.favorite is Side.HOME
    assert score_odds(3.0, 4.0).chance.favorite is Side.VISITOR


def test_同じ見込みなら勝つ確率も同じ() -> None:
    odds = score_odds(3.5, 3.5)
    home = odds.share(lambda x: x.winner is Side.HOME)
    visitor = odds.share(lambda x: x.winner is Side.VISITOR)
    assert home == pytest.approx(visitor)


def test_スコアの散らばりが実際の試合の割合に近い() -> None:
    odds = score_odds(3.6, 3.4)
    for swing, rate in SWING_RATES.items():
        share = sum(one for score, one in odds.shares.items() if swing in swings_of(score))
        assert share == pytest.approx(rate, abs=0.015)


def test_延長の回が多いほど引き分けが減る() -> None:
    draws = [
        score_odds(3.5, 3.5, innings).share(lambda x: x.winner is None) for innings in (0, 3, 30)
    ]
    assert draws[0] > draws[1] > draws[2]
    assert draws[2] < 0.001


def test_得点の平均は見込みに近い() -> None:
    odds = score_odds(4.2, 3.6, 0)
    assert sum(x.home * share for x, share in odds.shares.items()) == pytest.approx(4.2, abs=0.01)
    assert sum(x.visitor * share for x, share in odds.shares.items()) == pytest.approx(
        3.6, abs=0.01
    )


def test_出やすい順に5つ出し4点差以上の確率を出す() -> None:
    odds = score_odds(4.2, 3.6)
    top = odds.top()
    assert len(top) == 5
    assert [x[1] for x in top] == sorted((x[1] for x in top), reverse=True)
    assert top[0][1] == odds.percent_of(top[0][0])
    assert odds.big_margin == pytest.approx(
        100 * odds.share(lambda x: abs(x.home - x.visitor) >= 4)
    )
    assert odds.percent_of(Score(99, 0)) == 0


@pytest.mark.parametrize(("home", "visitor"), [(0, 3), (3, -1)])
def test_得点の見込みが0以下なら止める(home: float, visitor: float) -> None:
    with pytest.raises(ValueError, match="見込み"):
        score_odds(home, visitor)


def test_確率の差と有利なほうを出す() -> None:
    assert Chance(54, 43, 3).gap == 11
    assert Chance(48, 48, 4).favorite is None
