# 仕様: PRC-results
from dataclasses import replace

import pytest

from tests.records import pitching, play, record
from yakiu.domain.feats import batter_kinds, batting_feats, home_run_word, pitching_feats
from yakiu.domain.game import Kind, PitchingLine, Side, Status

HR = Kind.HOME_RUN


@pytest.mark.parametrize(
    ("seq", "rbi", "word"),
    [(1, 1, "先頭打者本塁打"), (2, 1, "本塁打"), (5, 3, "本塁打"), (5, 4, "満塁本塁打")],
)
def test_本塁打の呼び方(seq: int, rbi: int, word: str) -> None:
    assert home_run_word(replace(play(Side.HOME, seq, 1, "甲", HR), rbi=rbi)) == word


@pytest.mark.parametrize(
    ("kinds", "feats"),
    [
        ([Kind.SINGLE, Kind.SINGLE], []),
        ([Kind.SINGLE, Kind.SINGLE, Kind.DOUBLE], ["猛打賞"]),
        ([HR, Kind.FLY_OUT, HR], ["1試合2本塁打"]),
        ([HR, Kind.TRIPLE, Kind.DOUBLE, Kind.SINGLE], ["猛打賞", "サイクル安打"]),
    ],
)
def test_打者の記録(kinds: list[Kind], feats: list[str]) -> None:
    plays = tuple(play(Side.HOME, i, 1, "甲", x) for i, x in enumerate(kinds, 2))
    # ほかの選手と、相手チームの打席は数えない
    others = (play(Side.HOME, 9, 2, "乙", HR), play(Side.VISITOR, 9, 1, "甲", HR))
    game = record(0, "db", "c", (3, 0), plays=(*plays, *others))
    assert list(batting_feats(batter_kinds(game, Side.HOME, "甲"))) == feats


def _line(  # noqa: PLR0913 試すときの数を、名前つきで渡すため
    outs: int,
    earned: int,
    *,
    strikeouts: int = 0,
    hits: int = 5,
    batters: int = 32,
    pitches: int = 120,
) -> PitchingLine:
    line = pitching(Side.HOME, 1, "甲", outs, earned)
    return replace(line, strikeouts=strikeouts, hits=hits, batters=batters, pitches=pitches)


@pytest.mark.parametrize(
    ("line", "feats"),
    [
        (_line(21, 2), ["ハイクオリティスタート（HQS）"]),
        (_line(20, 0), []),
        (_line(21, 3), []),
        (_line(15, 4, strikeouts=10), ["2桁奪三振"]),
        (_line(15, 4, strikeouts=9), []),
    ],
)
def test_先発の記録(line: PitchingLine, feats: list[str]) -> None:
    game = record(0, "db", "c", (5, 4))
    relief = pitching(Side.HOME, 2, "乙", 27 - line.outs, 0)
    assert list(pitching_feats(replace(game, pitching=(line, relief)), line)) == feats


def test_救援はHQSにしない() -> None:
    line = replace(_line(21, 0), line_no=2)
    game = replace(
        record(0, "db", "c", (5, 4)), pitching=(pitching(Side.HOME, 1, "乙", 6, 4), line)
    )
    assert list(pitching_feats(game, line)) == []


@pytest.mark.parametrize(
    ("lost", "line", "feat"),
    [
        (1, _line(27, 1), "完投"),
        (0, _line(27, 0), "完封"),
        (0, _line(27, 0, pitches=100), "完封"),
        (0, _line(27, 0, pitches=99), "完封、マダックス（99球の完封）"),
        (0, _line(27, 0, hits=0, batters=28), "ノーヒットノーラン"),
        (0, _line(27, 0, hits=0, batters=27), "完全試合"),
    ],
)
def test_1人で投げ切った試合(lost: int, line: PitchingLine, feat: str) -> None:
    game = replace(record(0, "db", "c", (5, lost)), pitching=(line,))
    assert "、".join(pitching_feats(game, line)) == f"{feat}、ハイクオリティスタート（HQS）"
    called = replace(game, status=Status.CALLED)
    assert list(pitching_feats(called, line)) == ["ハイクオリティスタート（HQS）"]


def test_0対0の引き分けは完封にしない() -> None:
    line = _line(27, 0, pitches=90)
    game = replace(record(0, "db", "c", (0, 0)), pitching=(line,))
    assert next(pitching_feats(game, line)) == "完投"
    assert not any("マダックス" in x for x in pitching_feats(game, line))


def test_失策で出た走者を併殺で消した試合は完全試合にしない() -> None:
    plays = (
        play(Side.VISITOR, 1, 1, "丙", Kind.ERROR),
        play(Side.VISITOR, 2, 2, "丁", Kind.DOUBLE_PLAY),
    )
    line = _line(27, 0, hits=0, batters=27)
    game = replace(record(0, "db", "c", (5, 0), plays=plays), pitching=(line,))
    assert next(pitching_feats(game, line)) == "ノーヒットノーラン"
