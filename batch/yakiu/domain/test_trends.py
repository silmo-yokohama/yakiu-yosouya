# 仕様: PRC-pick
from yakiu.domain.estimate import Material
from yakiu.domain.game import Side
from yakiu.domain.pick import Swing
from yakiu.domain.scoring import Score
from yakiu.domain.trends import Past, Tally, trends_of


def past(actual: Score, predicted: Score = Score(5, 0)) -> Past:  # noqa: B008 変えられない値のため
    return Past("t", "g", predicted, actual, {Material.FORM: Side.HOME})


def test_10試合たまった傾向だけを出す() -> None:
    nine = [past(Score(3, 0))] * 9
    empty = trends_of(nine)
    assert (empty.runs, empty.reasons, empty.swings) == ({}, {}, {})
    found = trends_of([*nine, past(Score(1, 4))])
    assert found.runs == {"t": -2.2, "g": 0.4}
    assert found.reasons == {Material.FORM: Tally(9, 10)}
    assert found.swings == {Swing.SHUTOUT: Tally(9, 10), Swing.BIG_MARGIN: Tally(0, 10)}


def test_予想がなければ空() -> None:
    assert trends_of([]).runs == {}


def test_逆のチームが大勝したら形が同じでも当たりとしない() -> None:
    found = trends_of([past(Score(0, 5))] * 10)
    assert found.swings == {Swing.SHUTOUT: Tally(0, 10), Swing.BIG_MARGIN: Tally(0, 10)}
