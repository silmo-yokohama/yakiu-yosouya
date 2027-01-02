# 仕様: PRC-pitches
from dataclasses import replace

import pytest

from tests.records import batting, nine, pitching, record
from yakiu.domain.game import GameRecord, InningRuns, Kind, PlateAppearance, Side
from yakiu.domain.pitches import (
    AtBat,
    Group,
    Pitch,
    Scene,
    Spot,
    agrees,
    same_name,
    spots_to_read,
    worth_going_on,
)

K, OUT, HIT = Kind.STRIKEOUT, Kind.FLY_OUT, Kind.SINGLE


def _plays(
    side: Side, inning: int, *kinds: Kind, pitchers: str = "甲甲甲甲", rbi: int = 0
) -> tuple[PlateAppearance, ...]:
    """rbi は、2人目の打点。"""
    return tuple(
        PlateAppearance(
            *(side, inning * 10 + i, inning, i, f"選手{i}", pitcher, kind, ""),
            rbi if i == 2 else 0,
        )
        for i, (kind, pitcher) in enumerate(zip(kinds, pitchers, strict=False), 1)
    )


def _game(*plays: tuple[PlateAppearance, ...], score: tuple[int, int] = (0, 0)) -> GameRecord:
    """ホームの得点は、全部7回裏に入る。"""
    return replace(
        record(0, "db", "c", score, plays=sum(plays, ())),
        innings=(InningRuns(Side.HOME, 7, score[0]),),
    )


def test_決勝点の打席をその回の何人目かと一緒に選ぶ() -> None:
    plays = _plays(Side.HOME, 7, Kind.DOUBLE, HIT, OUT, rbi=1)
    assert spots_to_read(_game(plays, score=(1, 0))) == (
        Group(Scene.DECIDING, (Spot(plays[1], 2),)),
    )


def test_三者連続三振の回は3打席を順に選ぶ() -> None:
    plays = _plays(Side.VISITOR, 3, K, K, K)
    assert spots_to_read(_game(plays)) == (
        Group(Scene.STRUCK_OUT, tuple(Spot(x, i) for i, x in enumerate(plays, 1))),
    )


@pytest.mark.parametrize(
    "plays",
    [
        _plays(Side.VISITOR, 3, K, K, OUT),
        # ヒットを挟んだ3つの三振
        _plays(Side.VISITOR, 3, K, HIT, K, K),
        # 途中で投手が代わった
        _plays(Side.VISITOR, 3, K, K, K, pitchers="甲甲乙"),
        _plays(Side.VISITOR, 3, K, K),
    ],
)
def test_イマキュレートイニングになりえない回は読まない(
    plays: tuple[PlateAppearance, ...],
) -> None:
    assert spots_to_read(_game(plays)) == ()


@pytest.mark.parametrize(
    ("scene", "pitches", "going"),
    [(Scene.STRUCK_OUT, 3, True), (Scene.STRUCK_OUT, 4, False), (Scene.DECIDING, 3, False)],
)
def test_4球以上使った打席が出たら続きを読まない(
    scene: Scene, pitches: int, *, going: bool
) -> None:
    assert worth_going_on(scene, [Pitch("", None)] * pitches) is going


@pytest.mark.parametrize(
    ("known", "shown", "same"),
    [
        ("見本", "見本 太郎", True),
        ("見本　太郎", "見本 太郎", True),
        ("見本太", "見本 次郎", False),
        ("高崎", "髙﨑 太郎", True),
        ("", "見本 太郎", False),
    ],
)
def test_名字だけでも同じ人と見る(known: str, shown: str, *, same: bool) -> None:
    assert same_name(known, shown) is same


def test_申告敬遠で決まった試合は読む打席がない() -> None:
    plays = _plays(Side.HOME, 7, HIT, Kind.INTENTIONAL_WALK, rbi=1)
    assert spots_to_read(_game(plays, score=(1, 0))) == ()


@pytest.mark.parametrize(
    ("kind", "pitches", "balls", "ended", "same"),
    [
        (HIT, 1, 0, True, True),
        # 打席の途中までのページ
        (HIT, 1, 1, False, False),
        (Kind.WALK, 5, 4, False, True),
        (Kind.WALK, 4, 4, True, True),
        (Kind.WALK, 4, 3, False, False),
        (K, 3, 0, True, True),
        (K, 2, 0, True, False),
    ],
)
def test_最後の球までそろった打席だけを使う(
    kind: Kind, pitches: int, balls: int, *, ended: bool, same: bool
) -> None:
    (play,) = _plays(Side.HOME, 7, kind)
    game = replace(
        _game((play,)),
        batting=batting(Side.HOME, nine()),
        pitching=(pitching(Side.VISITOR, 1, "甲", 24, 1),),
    )
    found = AtBat("選手1", "甲", (Pitch("", None),) * pitches, balls, ended=ended)
    assert agrees(found, game, Spot(play, 1)) is same
