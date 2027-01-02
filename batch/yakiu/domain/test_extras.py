# 仕様: PRC-pitches, PRC-results
from dataclasses import replace

import pytest

from tests.records import batting, nine, pitching, record
from yakiu.domain.extras import extras_of
from yakiu.domain.game import GameRecord, InningRuns, Kind, PlateAppearance, Side
from yakiu.domain.pitches import Pitch, Spot, spots_to_read
from yakiu.domain.source import Source

FAST = Pitch("ストレート", 150)


def _game() -> GameRecord:
    """7回裏の本塁打で決まり、3回表が三者連続三振だった試合。"""
    homer = PlateAppearance(Side.HOME, 1, 7, 1, "選手1", "投手乙", Kind.HOME_RUN, "", 1)
    struck = tuple(
        PlateAppearance(Side.VISITOR, i, 3, i, f"選手{i}", "投手甲", Kind.STRIKEOUT, "", 0)
        for i in (1, 2, 3)
    )
    return replace(
        record(0, "db", "c", (1, 0), lines=batting(Side.HOME, nine()), plays=(homer, *struck)),
        innings=(InningRuns(Side.HOME, 7, 1),),
        pitching=(
            pitching(Side.HOME, 1, "投手甲", 27, 0),
            pitching(Side.VISITOR, 1, "投手乙", 24, 1),
        ),
    )


GAME = _game()
DECIDING, STRUCK = (x.spots for x in spots_to_read(GAME))


def _texts(known: dict[Spot, tuple[Pitch, ...]]) -> list[str]:
    return [x.text for x in extras_of(GAME, known)]


@pytest.mark.parametrize(
    ("last", "shown"),
    [
        (Pitch("フォーク", 138), "3球目で、フォーク、138km"),
        (Pitch("フォーク", None), "3球目で、フォーク"),
        (Pitch("", 138), "3球目で、138km"),
    ],
)
def test_決勝点になった打席の最後の球を話す(last: Pitch, shown: str) -> None:
    (text,) = _texts({DECIDING[0]: (FAST, FAST, last)})
    assert text == (f"決勝点になったDeNAの選手1の打席。投手乙が投げた最後の球は{shown}")


def test_球種も球速も出ていない打席は話さない() -> None:
    assert _texts({DECIDING[0]: (Pitch("", None),)}) == []


def test_3人とも3球三振ならイマキュレートイニングと言う() -> None:
    known = dict.fromkeys(STRUCK, (FAST,) * 3)
    (fact,) = extras_of(GAME, known)
    assert "DeNAの投手甲が、3回に3者連続の3球三振" in fact.text
    assert "イマキュレートイニング" in fact.text
    assert fact.sources == {Source.NPB, Source.SPORTSNAVI}


@pytest.mark.parametrize("pitches", [4, 0])
def test_1人でも3球でないか読めていなければ言わない(pitches: int) -> None:
    known = dict.fromkeys(STRUCK[:2], (FAST,) * 3) | {STRUCK[2]: (FAST,) * pitches}
    assert _texts(known) == []


def test_両方ある試合では番号を分けて並べる() -> None:
    known = {DECIDING[0]: (Pitch("フォーク", 138),), **dict.fromkeys(STRUCK, (FAST,) * 3)}
    found = extras_of(GAME, known)
    assert [x.fact_id for x in found] == ["f1", "f2"]
    assert "フォーク" in found[0].text
    assert "イマキュレートイニング" in found[1].text
