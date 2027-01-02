# 仕様: PRC-replay, PRC-estimate, PRC-lineup
from dataclasses import replace
from datetime import date, timedelta

import pytest

from tests.records import FIELD, OPENING, WITHOUT_DH, batting, nine, record
from yakiu.domain.estimate import Estimate, Sample
from yakiu.domain.forecast import Settings
from yakiu.domain.game import GameRecord, MoveKind, RosterMove, Side
from yakiu.domain.season import season_of
from yakiu.domain.teams import LEAGUE_OF
from yakiu.domain.trial import Extras, LineupSummary, Span, run_lineup_trial, run_trial, summarize


def day(offset: int, opening: date = OPENING) -> Span:
    return Span(opening + timedelta(days=offset), opening + timedelta(days=offset + 1))


def season(last: tuple[int, int] = (5, 3)) -> list[GameRecord]:
    """40日間。最後の日だけ、スコアを変えられる。"""
    return [record(x, "h", "f", (5, 3) if x < 39 else last) for x in range(40)]


def test_その日と後の記録は計算を変えない() -> None:
    (before,) = run_trial(season(), day(39), LEAGUE_OF)
    (after,) = run_trial([*season((0, 9)), record(40, "h", "f", (0, 20))], day(39), LEAGUE_OF)
    assert before.forecast.estimate == after.forecast.estimate


def test_後の日に終わった続きの試合はまだ使わない() -> None:
    late = record(10, "h", "f", (0, 20), ended=60)
    (found,) = run_trial([*season(), late], day(39), LEAGUE_OF)
    (plain,) = run_trial(season(), day(39), LEAGUE_OF)
    assert found.forecast.estimate == plain.forecast.estimate


def test_引き分けを除いた勝敗の当たりと点の誤差を数える() -> None:
    hit = run_trial(season(), day(39), LEAGUE_OF)
    miss = run_trial(season((0, 9)), day(39), LEAGUE_OF)
    draw = run_trial(season((2, 2)), day(39), LEAGUE_OF)
    found = summarize([*hit, *miss, *draw])
    assert (found.games, found.decided, found.hits) == (3, 2, 1)
    home, visitor = hit[0].forecast.estimate.home, hit[0].forecast.estimate.visitor
    errors = [abs(home - 5), abs(visitor - 3), home, 9 - visitor, home - 2, visitor - 2]
    assert found.run_error == pytest.approx(sum(errors) / 6)


def test_材料のない最初の日は飛ばし1試合もなければ0() -> None:
    assert run_trial(season(), day(0), LEAGUE_OF) == ()
    assert summarize([]).run_error == 0


def lined(offset: int, home: str, players: list[str], *, opening: date = OPENING) -> GameRecord:
    """セ・リーグの球場では、9番が投手。"""
    last = "指" if home == "h" else "投"
    positions = (*FIELD[:8], last)
    lines = batting(Side.HOME, players, positions=positions) + batting(
        Side.VISITOR, [f"敵{x}" for x in range(9)], positions=positions
    )
    return record(offset, home, "f" if home == "h" else "g", (1, 0), lines=lines, opening=opening)


def test_スタメンの予測を本番と比べて数える() -> None:
    games = [lined(0, "h", nine()), lined(1, "h", nine((9, "新顔")))]
    assert run_lineup_trial(games, [], day(1), LEAGUE_OF) == LineupSummary(17, 18)
    # 指名打者のない試合では、両チーム8人ずつ
    games = [
        lined(0, "t", nine(), opening=WITHOUT_DH),
        lined(1, "t", nine((8, "新顔")), opening=WITHOUT_DH),
    ]
    assert run_lineup_trial(games, [], day(1, WITHOUT_DH), LEAGUE_OF) == LineupSummary(15, 16)


def test_その日の公示はまだ使わない() -> None:
    games = [lined(0, "h", nine()), lined(1, "h", nine())]
    moves = [
        RosterMove(OPENING + timedelta(days=x), "h", MoveKind.REMOVED, p, p, "")
        for x, p in ((0, "選手1"), (1, "選手2"))
    ]
    assert run_lineup_trial(games, moves, day(1), LEAGUE_OF).hits == 17


def test_昨季の成績と欠場の差を渡して試せる() -> None:
    last = season_of(season())
    absences = {season()[0].key.game_id: {Side.HOME: -4 / 143}}
    (found,) = run_trial(season(), day(0), LEAGUE_OF, extras=Extras(last, absences))
    assert found.forecast.includes_last_season
    assert found.forecast.estimate.parts[3].home == pytest.approx(-0.13986, abs=1e-5)


def test_その朝までの今季のFIPを日ごとに渡して試せる() -> None:
    settings = Settings(last_fip={})
    fip = {
        OPENING + timedelta(days=38): {"先発甲": Sample(50, 100)},
        OPENING + timedelta(days=39): {"先発甲": Sample(80, 100)},
    }
    (found,) = run_trial(season(), day(39), LEAGUE_OF, settings, Extras(fip=fip))
    # その日の値だけを使う。4点 × 20% × 9回のうち6回 × 50%
    assert found.forecast.estimate.parts[1].visitor == pytest.approx(-4 * 0.2 * 6 / 9 * 0.5)


def test_見込みが同点の試合は決着に数えて当たりにしない() -> None:
    # 勝つと出たチームがないので、どちらが勝っても当たりではない
    for score in ((0, 9), (9, 0)):
        (won,) = run_trial(season(score), day(39), LEAGUE_OF)
        even = replace(won, forecast=replace(won.forecast, estimate=Estimate(3, ())))
        found = summarize([even])
        assert (found.decided, found.hits) == (1, 0)
