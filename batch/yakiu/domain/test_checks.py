# 仕様: PRC-results, PRC-replay
# 設計: DAT-games
from dataclasses import replace

import pytest

from tests.samples import DAY, QUIET, TEAMS, Team, box_html, home_win
from yakiu.domain.checks import against_schedule, problems
from yakiu.domain.game import (
    BattingLine,
    Decision,
    GameRecord,
    PitchingLine,
    ScheduledGame,
    Side,
    Status,
)
from yakiu.sources.npb_box import read_box

GAME = read_box(home_win(), ended_on=DAY, teams=TEAMS)
TIE = read_box(box_html(Team([QUIET] * 12), Team([QUIET] * 12)), ended_on=DAY, teams=TEAMS)


FIRST = next(x for x in GAME.batting if x.side is Side.HOME)
AWAY, HOME = GAME.pitching


def batting(line: BattingLine) -> GameRecord:
    """ホームの1番打者の行だけを替える。"""
    return replace(GAME, batting=tuple(line if x is FIRST else x for x in GAME.batting))


def pitching(line: PitchingLine) -> GameRecord:
    """1人ずつしか投げていない試合の、片方の投手の行を替える。"""
    return replace(GAME, pitching=tuple(line if x.side is line.side else x for x in GAME.pitching))


def test_合っている試合には理由が出ない() -> None:
    assert problems(GAME) == ()
    assert problems(TIE) == ()


@pytest.mark.parametrize(
    ("game", "reason"),
    [
        (replace(GAME, home_runs=2), "回ごとの得点の合計"),
        (replace(GAME, home_runs=None), "得点か終わった日がない"),
        (replace(GAME, ended_on=None), "得点か終わった日がない"),
        (batting(replace(FIRST, runs=2)), "選手の得点の合計"),
        (batting(replace(FIRST, positions="打")), "先発した打者の人数"),
        (batting(replace(FIRST, at_bats=9)), "打数"),
        (batting(replace(FIRST, hits=9)), "の安打"),
        (batting(replace(FIRST, rbi=9)), "打点"),
        (pitching(replace(AWAY, runs=2)), "失点の合計"),
        (pitching(replace(AWAY, earned_runs=2)), "自責点が失点より多い"),
        (pitching(replace(AWAY, hits=9)), "被安打"),
        (pitching(replace(AWAY, home_runs=9)), "被本塁打"),
        (pitching(replace(AWAY, walks=9)), "四球"),
        (pitching(replace(AWAY, hit_by_pitch=9)), "死球"),
        (pitching(replace(AWAY, strikeouts=99)), "三振"),
        (pitching(replace(HOME, decision=Decision.NONE)), "winの印"),
        (pitching(replace(AWAY, decision=Decision.WIN)), "winの印"),
        (pitching(replace(HOME, decision=Decision.LOSS)), "lossの印"),
        (
            replace(TIE, pitching=tuple(replace(x, decision=Decision.WIN) for x in TIE.pitching)),
            "winの印",
        ),
    ],
)
def test_1か所でも合わなければ理由が出る(game: GameRecord, reason: str) -> None:
    assert any(reason in problem for problem in problems(game))


@pytest.mark.parametrize(("outs", "fits"), [(20, False), (21, True), (24, True), (25, False)])
def test_最後の回だけは3つのアウトの前に終わってよい(outs: int, *, fits: bool) -> None:
    # ホームが8回攻撃した試合なので、ビジターの投手のアウトは21から24
    found = problems(pitching(replace(AWAY, outs=outs)))
    assert any("投球回" in problem for problem in found) is not fits


def cleared(status: Status) -> GameRecord:
    return GameRecord(GAME.key, GAME.competition, GAME.place, status)


def test_成立していない試合は成績も終わった日も持たない() -> None:
    game = cleared(Status.NO_GAME)
    assert problems(game) == ()
    assert problems(replace(game, ended_on=DAY)) != ()
    assert problems(replace(game, innings=GAME.innings)) != ()


ROW = ScheduledGame(GAME.key, "見本", "14:00", Status.SCHEDULED, 1, 0)


@pytest.mark.parametrize(
    ("game", "row", "fits"),
    [
        (GAME, ROW, True),
        (GAME, replace(ROW, home_runs=2), False),
        (GAME, replace(ROW, visitor_runs=2), False),
        (GAME, replace(ROW, home_runs=None), False),
        (GAME, replace(ROW, key=replace(ROW.key, round_no=5)), False),
        (cleared(Status.CANCELLED), replace(ROW, status=Status.CANCELLED), True),
        (cleared(Status.CANCELLED), replace(ROW, status=None), False),
        (cleared(Status.CANCELLED), ROW, False),
    ],
)
def test_日程のページと比べる(game: GameRecord, row: ScheduledGame, *, fits: bool) -> None:
    assert (against_schedule(game, row) == ()) is fits
