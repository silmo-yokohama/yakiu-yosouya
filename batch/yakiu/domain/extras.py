# 仕様: PRC-pitches, PRC-results
"""1球ごとの記録から、答え合わせの「おまけの一言」の材料を作る。"""

from collections.abc import Iterator, Mapping, Sequence

from yakiu.domain.game import OUTS_PER_INNING, GameRecord
from yakiu.domain.moments import team_name
from yakiu.domain.pitches import LEAST_TO_STRIKE_OUT, Pitch, Spot, spots_to_read
from yakiu.domain.source import Source
from yakiu.domain.writing import Fact

# 打者と投手の名前は NPB公式の記録から取る。どちらを止めても、この材料で書いた文が消えるようにする
_SOURCES = frozenset({Source.NPB, Source.SPORTSNAVI})


def extras_of(game: GameRecord, known: Mapping[Spot, Sequence[Pitch]]) -> tuple[Fact, ...]:
    """known は、読めた打席だけ。番号は、ほかの材料の番号と重ならない形にする。"""
    texts = [x for spots in spots_to_read(game) for x in _texts(game, spots, known)]
    return tuple(Fact(f"p{i}", x, _SOURCES) for i, x in enumerate(texts, 1))


def _texts(
    game: GameRecord, spots: Sequence[Spot], known: Mapping[Spot, Sequence[Pitch]]
) -> Iterator[str]:
    if len(spots) == 1:
        yield from _deciding(game, spots[0], known.get(spots[0], ()))
    elif all(len(known.get(x, ())) == LEAST_TO_STRIKE_OUT for x in spots):
        play = spots[0].play
        pitcher = _names(game).get(play.pitcher_id, "")
        yield (
            f"{team_name(game, play.side.other)}の{pitcher}が、{play.inning}回に"
            f"{OUTS_PER_INNING}者連続の{LEAST_TO_STRIKE_OUT}球三振"
            f"（{OUTS_PER_INNING * LEAST_TO_STRIKE_OUT}球で{OUTS_PER_INNING}人。"
            "イマキュレートイニング）"
        )


def _deciding(game: GameRecord, spot: Spot, pitches: Sequence[Pitch]) -> Iterator[str]:
    """決勝点になった打席の、最後の球。球種も球速も出ていなければ、何も出さない。"""
    if not pitches:
        return
    last, play, names = pitches[-1], spot.play, _names(game)
    shown = "、".join(x for x in (last.kind, f"{last.speed}km" if last.speed else "") if x)
    if shown:
        yield (
            f"決勝点になった{team_name(game, play.side)}の{names.get(play.batter_id, '')}の打席。"
            f"{names.get(play.pitcher_id, '')}が投げた最後の球は{len(pitches)}球目で、{shown}"
        )


def _names(game: GameRecord) -> Mapping[str, str]:
    names = {x.player_id: x.name for x in game.batting}
    return names | {x.player_id: x.name for x in game.pitching}
