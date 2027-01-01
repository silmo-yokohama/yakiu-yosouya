# 仕様: PRC-estimate, PRC-dh
from dataclasses import replace

import pytest

from tests.records import record
from yakiu.domain.game import Competition, Status
from yakiu.domain.season import FILL_GAMES, Pitching, Season, Totals, season_of


def test_得点と失点と投手の成績を試合ごとに足す() -> None:
    season = season_of([record(0, "t", "g", (4, 2)), record(1, "g", "t", (3, 1))])
    assert season.teams["t"] == Totals(
        2, 5, 5, home_games=1, home_runs=6, away_runs=4, outs=54, start_outs=36
    )
    assert season.teams["t"].park == pytest.approx(6 / 4)
    # 先発甲は、0日目の阪神と1日目の巨人で投げ、2点と1点を取られた
    assert season.pitchers["先発甲"] == Pitching(36, 3, 2, 36)
    assert season.pitchers["救援tghome"] == Pitching(9, 0, 0, 0)


def test_クライマックスと日本シリーズは数えない() -> None:
    games = [
        record(0, "t", "g", (4, 2), competition=Competition.CLIMAX),
        record(1, "t", "h", (4, 2), competition=Competition.JAPAN_SERIES),
    ]
    assert season_of(games).teams == {}


def test_掛ける数を渡すと得点と失点と球場の点が同じ割合で上がる() -> None:
    season = season_of([record(0, "t", "g", (4, 2))], lambda _: 1.5)
    assert season.teams["t"] == Totals(1, 6, 3, home_games=1, home_runs=9, outs=27, start_outs=18)
    assert season.pitchers["先発甲"].runs == 3


def test_今季の試合が増えるほど昨季の割合が減る() -> None:
    last = Totals(140, 560, 560)
    for games in (0, 10, FILL_GAMES - 1, FILL_GAMES, FILL_GAMES + 1):
        mixed = Totals(games, 0, 0).filled(last)
        lack = max(0, FILL_GAMES - games)
        assert mixed.games == pytest.approx(max(games, FILL_GAMES))
        assert mixed.scored == pytest.approx(4 * lack)


def test_昨季の記録がなければ今季だけを使う() -> None:
    assert Totals(3, 9, 6).filled(Totals()) == Totals(3, 9, 6)


def test_球場を比べられないときは平均とみなす() -> None:
    assert Totals().park == 1
    assert Totals(1, 4, 2, home_games=1, home_runs=6).park == 1


def test_途中まで得点の入った続きありの試合は数えない() -> None:
    game = replace(record(0, "t", "g", (4, 2)), status=Status.SUSPENDED)
    assert season_of([game]) == Season({}, {})
