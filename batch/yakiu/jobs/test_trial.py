# 仕様: PRC-replay, PRC-estimate, PRC-lineup, PRC-dh
# 設計: DAT-games, DAT-moves
from datetime import timedelta

import pytest

from tests.records import WITHOUT_DH, batting, nine, play, record
from tests.samples import MemoryDatabase
from yakiu.domain.estimate import Weights
from yakiu.domain.forecast import SPEC_SETTINGS, Settings
from yakiu.domain.game import Competition, Kind, Side
from yakiu.domain.trial import LineupSummary, Span
from yakiu.jobs.trial import try_season
from yakiu.store.games import save_game

SEASON = Span(WITHOUT_DH, WITHOUT_DH + timedelta(days=5))


def test_残した記録から当たりとスタメンと指名打者の上げ幅を出す() -> None:
    database = MemoryDatabase()
    lines = batting(Side.HOME, nine()) + batting(Side.VISITOR, nine())
    plays = (
        play(Side.HOME, 1, 1, "選手1", Kind.SINGLE),
        play(Side.HOME, 2, 2, "選手2", Kind.GROUND_OUT),
        play(Side.HOME, 3, 9, "先発甲", Kind.STRIKEOUT),
    )
    for offset in range(3):
        save_game(
            database, record(offset, "t", "g", (3, 1), lines=lines, plays=plays, opening=WITHOUT_DH)
        )
    climax = record(
        4, "t", "g", (0, 9), competition=Competition.CLIMAX, lines=lines, opening=WITHOUT_DH
    )
    save_game(database, climax)
    report = try_season(
        database,
        SEASON,
        WITHOUT_DH + timedelta(days=1),
        {"仕様書": SPEC_SETTINGS, "ホームだけ": Settings(Weights(0, 0, 0, 0))},
    )
    # 1日目は材料にだけ使い、クライマックスシリーズは数えない
    assert [(x.games, x.hits) for x in report.by_settings.values()] == [(2, 2), (2, 2)]
    assert report.by_settings["仕様書"].run_error < report.by_settings["ホームだけ"].run_error
    assert report.lineup == LineupSummary(32, 32)
    # 投手の三振1つが -0.47点で、1試合4点
    assert report.dh_uplift == pytest.approx(1 + 0.47 / 4)


def test_記録がなければ0() -> None:
    report = try_season(MemoryDatabase(), SEASON, WITHOUT_DH)
    assert report.by_settings["失点率で代用"].games == 0
    assert report.lineup == LineupSummary(0, 0)
    assert report.dh_uplift == 1
