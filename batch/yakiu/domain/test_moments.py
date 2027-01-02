# 仕様: PRC-results
from dataclasses import replace

import pytest

from tests.records import batting, nine, pitching, record
from yakiu.domain.game import GameRecord, InningRuns, Kind, PlateAppearance, Side
from yakiu.domain.moments import Loaded, loaded_of, moment_texts, turns_of

OUT, HIT, WALK = Kind.FLY_OUT, Kind.SINGLE, Kind.WALK


def _plays(side: Side, inning: int, *results: tuple[Kind, int]) -> tuple[PlateAppearance, ...]:
    """results は、打席の結果と打点。"""
    return tuple(
        PlateAppearance(side, inning * 100 + i, inning, i, f"選手{i}", "投手甲", kind, "", rbi)
        for i, (kind, rbi) in enumerate(results, 1)
    )


def _game(
    score: tuple[int, int], innings: str, plays: tuple[PlateAppearance, ...] = ()
) -> GameRecord:
    """innings は「7裏2」を空白でつないだもの。ホームは DeNA、ビジターは広島。"""
    return replace(
        record(0, "db", "c", score, lines=batting(Side.HOME, nine()), plays=plays),
        innings=tuple(
            InningRuns(Side.HOME if x[-2] == "裏" else Side.VISITOR, int(x[:-2]), int(x[-1]))
            for x in innings.split()
        ),
    )


def _loaded(runs: int, *results: tuple[Kind, int]) -> tuple[Loaded, ...]:
    return loaded_of(_game((runs, 0), f"7裏{runs}", _plays(Side.HOME, 7, *results)))


def test_無死満塁で点が入らなかった回を見つける() -> None:
    found = _loaded(0, (HIT, 0), (WALK, 0), (HIT, 0), (OUT, 0), (Kind.DOUBLE_PLAY, 0))
    assert found == (Loaded(Side.HOME, 7, 0, 0, ("投手甲",)),)


def test_犠打もアウトに数える() -> None:
    found = _loaded(0, (HIT, 0), (HIT, 0), (Kind.SAC_BUNT, 0), (WALK, 0), (Kind.DOUBLE_PLAY, 0))
    assert found == (Loaded(Side.HOME, 7, 1, 0, ("投手甲",)),)


@pytest.mark.parametrize(("outs", "count"), [(24, 1), (25, 0)])
def test_サヨナラの回の満塁は投手の記録とアウトの数が合うときだけ(outs: int, count: int) -> None:
    plays = _plays(Side.HOME, 9, (HIT, 0), (WALK, 0), (HIT, 0), (HIT, 1))
    game = replace(
        _game((1, 0), "9裏1", plays), pitching=(pitching(Side.VISITOR, 1, "投手甲", outs, 1),)
    )
    assert [(x.outs, x.runs) for x in loaded_of(game)] == [(0, 1)] * count


def test_満塁のあとに入った点だけを数える() -> None:
    found = _loaded(
        3, (Kind.HOME_RUN, 1), (OUT, 0), (HIT, 0), (HIT, 0), (WALK, 0), (HIT, 2), (OUT, 0), (OUT, 0)
    )
    assert found == (Loaded(Side.HOME, 7, 1, 2, ("投手甲",)),)


@pytest.mark.parametrize(
    ("runs", "results"),
    [
        # 塁に3人いたことがない
        (0, ((HIT, 0), (HIT, 0), (OUT, 0), (OUT, 0), (OUT, 0))),
        # アウトが1つ足りない。盗塁死などで、塁の人数が減っている
        (0, ((HIT, 0), (HIT, 0), (HIT, 0), (OUT, 0), (OUT, 0))),
        # 振り逃げで、アウトを1つ多く数えている
        (0, ((HIT, 0), (HIT, 0), (HIT, 0), (OUT, 0), (OUT, 0), (Kind.STRIKEOUT, 0), (OUT, 0))),
        # 打点の付かない得点がある
        (1, ((HIT, 0), (HIT, 0), (HIT, 0), (OUT, 0), (OUT, 0), (OUT, 0))),
    ],
)
def test_塁の人数が確かでない回は場面にしない(
    runs: int, results: tuple[tuple[Kind, int], ...]
) -> None:
    assert _loaded(runs, *results) == ()


def test_勝ち負けの形が変わった回だけを進んだ順に並べる() -> None:
    game = _game((6, 4), "1表0 1裏1 2表1 2裏0 3表2 3裏0 4表0 4裏1 5表0 5裏3 6表1 6裏1")
    assert [(x.inning, x.what, x.home, x.visitor) for x in turns_of(game)] == [
        (1, "先制", 1, 0),
        (2, "同点", 1, 1),
        (3, "勝ち越し", 1, 3),
        (5, "逆転", 5, 3),
    ]


def test_同じ回は表を先に見る() -> None:
    assert [x.what for x in turns_of(_game((1, 1), "3表1 3裏1"))] == ["先制", "同点"]


def test_打席が決まらなくてもサヨナラ勝ちと書く() -> None:
    assert list(moment_texts(_game((1, 0), "9裏1"))) == [
        "9回裏にDeNAが1点を取って先制、サヨナラ勝ち。スコアは 1-0"
    ]


def _deciding(game: GameRecord) -> list[str]:
    return [x for x in moment_texts(game) if x.startswith("決勝点")]


def test_最後にリードを奪った打席を決勝点とする() -> None:
    plays = _plays(Side.HOME, 5, (HIT, 0), (WALK, 0), (HIT, 1), (Kind.DOUBLE, 1), (HIT, 1))
    game = _game((3, 2), "1表1 5表0 5裏3 6表1", plays)
    assert _deciding(game) == ["決勝点は5回裏、DeNAの選手4の二塁打（打点1点）"]


def test_9回からの裏に勝ち越したらサヨナラと書く() -> None:
    plays = _plays(Side.HOME, 9, (OUT, 0), (Kind.HOME_RUN, 1))
    assert _deciding(_game((1, 0), "9裏1", plays)) == [
        "決勝点は9回裏、DeNAの選手2のサヨナラの本塁打（打点1点）"
    ]


def test_9回の表の勝ち越しはサヨナラにしない() -> None:
    plays = _plays(Side.VISITOR, 9, (HIT, 0), (HIT, 0), (HIT, 0), (WALK, 1))
    texts = list(moment_texts(_game((0, 1), "9表1 9裏0", plays)))
    assert texts[1] == "決勝点は9回表、広島の選手4の押し出しの四球（打点1点）"
    assert not any("サヨナラ" in x for x in texts)


def test_引き分けでは先に点を取った側にも決勝点を書かない() -> None:
    assert _deciding(_game((1, 1), "1表0 1裏1 5表1", _plays(Side.HOME, 1, (HIT, 1)))) == []


@pytest.mark.parametrize(
    ("score", "innings"),
    [((1, 1), "1表1 5裏1"), ((2, 1), "1表1 5裏2")],
    ids=["引き分け", "打点の付かない得点"],
)
def test_決勝点の打席が決まらない試合では書かない(score: tuple[int, int], innings: str) -> None:
    plays = _plays(Side.HOME, 5, (HIT, 0), (HIT, 1))
    assert _deciding(_game(score, innings, plays)) == []


def test_場面を材料の文にする() -> None:
    lost = _plays(Side.HOME, 7, (HIT, 0), (WALK, 0), (HIT, 0), (OUT, 0), (OUT, 0), (OUT, 0))
    won = _plays(
        Side.HOME, 8, (OUT, 0), (HIT, 0), (WALK, 0), (HIT, 0), (HIT, 2), (OUT, 0), (OUT, 0)
    )
    game = _game((2, 1), "1表1 7裏0 8裏2", lost + won)
    game = replace(game, pitching=(*game.pitching, pitching(Side.VISITOR, 3, "投手甲", 3, 0)))
    assert list(moment_texts(game)) == [
        "1回表に広島が1点を取って先制。スコアは 0-1",
        "8回裏にDeNAが2点を取って逆転。スコアは 2-1",
        "決勝点は8回裏、DeNAの選手5の安打（打点2点）",
        "DeNAは7回裏に無死満塁としたが、そこからは無得点。抑えたのは投手甲",
        "DeNAは8回裏に1死満塁とし、そこから2点",
    ]
