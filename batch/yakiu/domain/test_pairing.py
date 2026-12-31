# 設計: DAT-plays
import pytest

from yakiu.domain.game import Decision, Kind, PitchingLine, Side
from yakiu.domain.pairing import Cell, RecordError, in_order, pair


def cell(slot: int, column: int = 0) -> Cell:
    return Cell(column, column + 1, slot, f"b{slot}", Kind.STRIKEOUT, "", 0)


def pitcher(name: str, batters: int) -> PitchingLine:
    counts = (0,) * 10
    return PitchingLine(Side.HOME, 1, name, name, Decision.NONE, 0, batters, *counts)


def test_前の回の最後の打者の次から並べる() -> None:
    cells = [cell(4, 1), cell(3), cell(1), cell(2)]
    assert [(x.column, x.slot) for x in in_order(cells)] == [(0, 1), (0, 2), (0, 3), (1, 4)]


def test_9番の次は1番に戻る() -> None:
    cells = [*(cell(n) for n in range(1, 10)), cell(1, 1)]
    assert [x.slot for x in in_order(cells)] == [1, 2, 3, 4, 5, 6, 7, 8, 9, 1]


def test_同じ打順に打席が2つあれば止まる() -> None:
    with pytest.raises(RecordError, match="2つ"):
        list(in_order([cell(1), cell(1)]))


@pytest.mark.parametrize("cells", [[cell(2)], [cell(1), cell(3)], [cell(1), cell(3, 1)]])
def test_打順の打席が抜けていれば止まる(cells: list[Cell]) -> None:
    with pytest.raises(RecordError, match="打席がない"):
        list(in_order(cells))


def test_投げた順に打者の数だけ割り当てる() -> None:
    plays = pair(Side.VISITOR, [cell(1), cell(2), cell(3)], [pitcher("甲", 2), pitcher("乙", 1)])
    assert [(x.seq, x.pitcher_id) for x in plays] == [(1, "甲"), (2, "甲"), (3, "乙")]


@pytest.mark.parametrize("batters", [1, 3])
def test_打者の数が合わなければ止まる(batters: int) -> None:
    with pytest.raises(RecordError, match="合わない"):
        pair(Side.VISITOR, [cell(1), cell(2)], [pitcher("甲", batters)])
