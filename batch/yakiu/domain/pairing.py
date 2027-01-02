# 設計: DAT-plays
"""打順と投手ごとの打者の数から、どの打席をどの投手が投げたかを決める。"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from yakiu.domain.game import Kind, PitchingLine, PlateAppearance, Side

SLOTS = 9


class RecordError(ValueError):
    """記録の数字のつじつまが合わない。この試合は残さない。"""


class UnknownResultError(RecordError):
    """打席の結果の書き方を知らない。"""

    def __init__(self, word: str) -> None:
        super().__init__(f"打席の結果の書き方を知らない: {word}")
        self.word = word


@dataclass(frozen=True, slots=True)
class Cell:
    """打撃成績の表の、打席1つぶんのます。"""

    column: int
    inning: int
    slot: int
    batter_id: str
    kind: Kind
    direction: str
    rbi: int


def in_order(cells: Sequence[Cell]) -> Iterator[Cell]:
    """打順のとおりに並べる。前の列の最後の打者の次から始まらなければ止める。"""
    slot = 1
    for column in sorted({cell.column for cell in cells}):
        waiting = {cell.slot: cell for cell in cells if cell.column == column}
        if len(waiting) != sum(cell.column == column for cell in cells):
            message = f"{column}列目の同じ打順に、打席が2つある"
            raise RecordError(message)
        while waiting:
            if slot not in waiting:
                message = f"{column}列目で、打順{slot}番の打席がない"
                raise RecordError(message)
            yield waiting.pop(slot)
            slot = slot % SLOTS + 1


def pair(
    side: Side, cells: Sequence[Cell], pitching: Sequence[PitchingLine]
) -> tuple[PlateAppearance, ...]:
    """相手の投手を、投げた順に、対した打者の数だけ割り当てる。"""
    pitchers = [line.player_id for line in pitching for _ in range(line.batters)]
    if len(pitchers) != len(cells):
        message = f"打席は{len(cells)}、投手の対した打者は{len(pitchers)}で合わない"
        raise RecordError(message)
    return tuple(
        PlateAppearance(
            side=side,
            seq=seq,
            inning=cell.inning,
            slot=cell.slot,
            batter_id=cell.batter_id,
            pitcher_id=pitcher,
            kind=cell.kind,
            direction=cell.direction,
            rbi=cell.rbi,
        )
        for seq, (cell, pitcher) in enumerate(zip(in_order(cells), pitchers, strict=True), 1)
    )
