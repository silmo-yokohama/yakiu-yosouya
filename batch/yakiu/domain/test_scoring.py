# 仕様: PRC-scoring, PRC-lineup
import pytest

from tests.records import batting, nine, record
from yakiu.domain.game import Competition, Side, Status
from yakiu.domain.scoring import Mark, Score, grade, lineup_hits


@pytest.mark.parametrize(
    ("predicted", "actual", "mark"),
    [
        (Score(4, 2), (4, 2), Mark.EXACT),
        (Score(3, 3), (3, 3), Mark.EXACT),
        (Score(4, 2), (1, 0), Mark.HIT),
        (Score(3, 3), (0, 0), Mark.HIT),
        (Score(4, 2), (2, 4), Mark.MISS),
        (Score(4, 2), (2, 2), Mark.MISS),
        (Score(2, 2), (3, 2), Mark.MISS),
    ],
)
def test_点数まで合えば二重丸で勝敗だけなら丸(
    predicted: Score, actual: tuple[int, int], mark: Mark
) -> None:
    assert grade(predicted, record(0, "t", "g", actual)) is mark


def test_コールドゲームもそのスコアで採点する() -> None:
    assert grade(Score(3, 1), record(0, "t", "g", (3, 1), status=Status.CALLED)) is Mark.EXACT


@pytest.mark.parametrize(
    "status", [Status.CANCELLED, Status.NO_GAME, Status.SUSPENDED, Status.SCHEDULED]
)
def test_成立していない試合は採点しない(status: Status) -> None:
    game = record(0, "t", "g", (3, 1), status=status)
    assert grade(Score(3, 1), game) is None
    assert lineup_hits(["選手1"], game, Side.HOME) is None


def test_日本シリーズも採点する() -> None:
    game = record(0, "t", "h", (3, 1), competition=Competition.JAPAN_SERIES)
    assert grade(Score(2, 1), game) is Mark.HIT


def test_予測したスタメンのうち先発した人数を数える() -> None:
    lines = batting(Side.HOME, nine(), left=[3]) + batting(Side.VISITOR, ["控え3"] * 9)
    game = record(0, "t", "g", (3, 1), lines=lines)
    # 途中から出た選手と、相手のチームの選手は数えない
    assert lineup_hits(nine((1, "控え3"), (2, "ほか")), game, Side.HOME) == 7
    assert lineup_hits([], game, Side.HOME) == 0
