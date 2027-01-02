# 仕様: PRC-dh, PRC-lineup
from datetime import date

import pytest

from tests.records import OPENING, WITHOUT_DH, play, record
from yakiu.domain.dh import dh_scale, dh_uplift, fielders_of
from yakiu.domain.game import Competition, GameRecord, Kind, Side
from yakiu.domain.season import season_of
from yakiu.domain.teams import LEAGUE_OF


def game(
    home: str = "t",
    competition: Competition = Competition.REGULAR,
    slot: int = 9,
    opening: date = WITHOUT_DH,
) -> GameRecord:
    """打者は単打1本とアウト2つ。投手の先発甲は、アウト3つ。合計10点の試合。"""
    kinds = [Kind.SINGLE, Kind.GROUND_OUT, Kind.STRIKEOUT]
    plays = [play(Side.HOME, seq, seq, f"打者{seq}", kind) for seq, kind in enumerate(kinds, 1)]
    plays += [play(Side.HOME, seq, slot, "先発甲", Kind.STRIKEOUT) for seq in (4, 5, 6)]
    # 犠打は、投手のものも打者のものも数えない
    plays += [play(Side.HOME, 7, slot, "先発甲", Kind.SAC_BUNT)]
    return record(
        0, home, "g", (6, 4), plays=tuple(plays), competition=competition, opening=opening
    )


def test_9番の投手の打席を平均的な打者に置きかえた分だけ上げる() -> None:
    # 打者の平均を0にするアウトの値は -0.47 / 2 = -0.235。投手はアウト3つで -0.705点
    assert dh_uplift([game()], LEAGUE_OF) == pytest.approx(1 + 0.705 / 10)


def test_パの球場の試合とポストシーズンは見ない() -> None:
    assert dh_uplift([game(home="h")], LEAGUE_OF) == 1
    assert dh_uplift([game(competition=Competition.JAPAN_SERIES)], LEAGUE_OF) == 1


def test_セにも指名打者のある年の試合は直さない() -> None:
    assert dh_uplift([game(opening=OPENING)], LEAGUE_OF) == 1


@pytest.mark.parametrize(
    ("home", "opening", "count"),
    [("t", date(2026, 10, 1), 8), ("t", date(2027, 3, 26), 9), ("h", date(2026, 10, 1), 9)],
)
def test_セの球場だけ2026年まで投手を除いて8人(home: str, opening: date, count: int) -> None:
    assert fielders_of(game(home=home, opening=opening).key, LEAGUE_OF) == count


def test_9番でない打順に入った投手は置きかえない() -> None:
    assert dh_uplift([game(slot=8)], LEAGUE_OF) == 1


def test_試合がなければ上げない() -> None:
    assert dh_uplift([], LEAGUE_OF) == 1


def test_セの球場の試合だけを同じ割合で上げる() -> None:
    games = [
        record(0, "t", "h", (4, 2), opening=WITHOUT_DH),
        record(1, "h", "t", (4, 2), opening=WITHOUT_DH),
    ]
    teams = season_of(games, dh_scale(1.1, LEAGUE_OF)).teams
    assert teams["t"].scored == pytest.approx(4 * 1.1 + 2)
    assert teams["t"].allowed == pytest.approx(2 * 1.1 + 4)
    assert teams["t"].home_runs == pytest.approx(6 * 1.1)
    assert teams["h"].home_runs == 6
