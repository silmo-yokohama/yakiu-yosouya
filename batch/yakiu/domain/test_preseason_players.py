# 仕様: PRC-preseason
# 架空の見本。選手の番号、生まれた日、成績は、どれも作り物
from dataclasses import replace
from datetime import date

import pytest

from yakiu.domain.preseason_players import (
    FIELD,
    NEWCOMER_DEFENSE,
    NEWCOMER_OFFENSE,
    OUTSIDE,
    Player,
    SeasonWar,
    age_on_june_30,
    age_points,
    age_war,
    combined_season,
    dh_gain,
    key_player_gain,
    last_team_of,
    moves_war,
    projected_war,
)


def season(  # noqa: PLR0913 見本を短く書くため
    offense: float = 0,
    defense: float = 0,
    pitching: float = 0,
    *,
    appearances: int = 400,
    innings: float = 0,
    positions: tuple[str, ...] = (),
) -> SeasonWar:
    return SeasonWar(offense, defense, pitching, appearances, innings, frozenset(positions))


BATTER = Player(
    "b1",
    pitcher=False,
    born=date(2000, 1, 1),
    last_team="t",
    next_team="t",
    last=season(2, 1),
    before=season(1, 1),
)
PITCHER = replace(
    BATTER,
    player_id="p1",
    pitcher=True,
    last=season(pitching=3, appearances=0, innings=120),
    before=season(pitching=2, appearances=0, innings=100),
)


def test_翌年の見込みは野手と投手で別の重みを掛ける() -> None:
    assert projected_war(BATTER) == pytest.approx(0.43 * 3 + 0.39 * 2)
    assert projected_war(PITCHER) == pytest.approx(0.34 * 3 + 0.23 * 2)


def test_来日1年目は打者1と投手06で置く() -> None:
    newcomer = replace(BATTER, newcomer=True, last_team=None, last=None, before=None)
    assert projected_war(newcomer) == 1.0
    assert projected_war(replace(newcomer, pitcher=True)) == 0.6


def test_ドラフトの新人の見込みは0にする() -> None:
    assert projected_war(replace(BATTER, last_team=None, last=None, before=None)) == 0


def test_入った選手を足し出た選手を引き残った選手は数えない() -> None:
    moved = replace(BATTER, player_id="b2", next_team="g")
    left = replace(PITCHER, next_team=None)
    players = [BATTER, moved, left]
    assert moves_war(players, "g") == pytest.approx(projected_war(moved))
    assert moves_war(players, "t") == pytest.approx(-projected_war(moved) - projected_war(left))


def test_けがで半年休む選手は半分を出た分に数える() -> None:
    hurt = replace(BATTER, available=0.5)
    assert moves_war([hurt], "t") == pytest.approx(-projected_war(BATTER) / 2)


def test_出られる割合が0から1の外なら止まる() -> None:
    with pytest.raises(ValueError, match="割合"):
        replace(BATTER, available=50)


def test_年齢は6月30日の時点で数える() -> None:
    assert age_on_june_30(date(2002, 6, 30), 2027) == 25
    assert age_on_june_30(date(2002, 7, 1), 2027) == 24


@pytest.mark.parametrize(
    ("age", "batter", "pitcher"),
    [
        (24, 0.4, 0.4),
        (25, 0, 0),
        (30, 0, 0),
        (31, -0.3, 0),
        (33, -0.3, 0),
        (34, -0.6, -0.25),
    ],
)
def test_年齢の境目で足し引きが変わる(age: int, batter: float, pitcher: float) -> None:
    assert age_points(age, pitcher=False) == batter
    assert age_points(age, pitcher=True) == pitcher


def test_年齢は翌年その球団にいる主力だけを移ってきた人も含めて数える() -> None:
    young = replace(BATTER, born=date(2005, 1, 1))
    bench = replace(young, last=season(appearances=99))
    gone = replace(young, next_team="g")
    joined = replace(young, last_team="g")
    short = replace(PITCHER, born=date(1990, 1, 1), last=season(innings=19.9))
    veteran = replace(short, last=season(innings=20))
    assert age_war([young, bench, gone, short], "t", 2027) == pytest.approx(0.4)
    assert age_war([young, veteran], "t", 2027) == pytest.approx(0.15)
    assert age_war([joined], "t", 2027) == pytest.approx(0.4)


def test_主力の生まれた日がなければ止まる() -> None:
    with pytest.raises(ValueError, match="生まれた日"):
        age_war([replace(BATTER, born=None)], "t", 2027)


def fielder(name: str, offense: float, defense: float, *positions: str) -> Player:
    return replace(
        BATTER, player_id=name, last=season(offense, defense, positions=positions), before=None
    )


NINE = [fielder(f"n{spot}", 1, 0, spot) for spot in FIELD]


def test_DHの得は控えの打者の打つ分になる() -> None:
    assert dh_gain([*NINE, fielder("bench", 0.5, -2, "LF")], "t") == pytest.approx(0.43 * 0.5)


def test_守りの苦手な打者をDHに回して空いた所を埋める() -> None:
    slugger = fielder("slugger", 4, -3, "LF")
    others = [each for each in NINE if each.player_id != "nLF"]
    glove = fielder("glove", 0.5, 0.2, "LF")
    # DH がないと、左翼は 4-3=1。あると、DH の4と、左翼の0.7
    assert dh_gain([*others, slugger, glove], "t") == pytest.approx(0.43 * 3.7)


def test_投手と翌年いない選手は並びに入れない() -> None:
    absent = replace(fielder("gone", 9, 0, "LF"), next_team=None)
    with pytest.raises(ValueError, match="埋まらない"):
        dh_gain([*NINE[:-1], absent, PITCHER], "t")


def test_来日1年目の打者は打つ分をDHで使い守れる位置にも置ける() -> None:
    new = replace(BATTER, player_id="new", last=None, before=None, newcomer=True)
    assert dh_gain([*NINE, new], "t") == pytest.approx(NEWCOMER_OFFENSE)
    assert pytest.approx(projected_war(new)) == NEWCOMER_OFFENSE + NEWCOMER_DEFENSE
    placed = replace(new, positions=frozenset({"LF"}))
    bench = fielder("bench", 0.5, 0, "LF")
    # DH がないと、左翼は 1.0。あると、DH の1.3と、左翼の 0.43
    others = [each for each in NINE if each.player_id != "nLF"]
    assert dh_gain([*others, placed, bench], "t") == pytest.approx(0.3 + 0.43 * 0.5)


def test_途中で移った選手の記録は全部の球団の分を足す() -> None:
    both = combined_season(
        [season(1, 0.5, appearances=60, positions=("LF",)), season(2, -1, appearances=50)]
    )
    assert both
    assert (both.offense, both.defense, both.appearances) == (3, -0.5, 110)
    assert both.positions == {"LF"}
    assert combined_season([]) is None


@pytest.mark.parametrize(
    ("given", "next_team", "last", "before", "expected"),
    [
        (None, "g", {"t"}, set(), "t"),
        (None, "g", {"t", "g"}, set(), "g"),
        (None, "t", set(), {"t"}, "t"),
        (None, "t", set(), set(), None),
        ("t", "g", set(), {"t"}, "t"),
        (OUTSIDE, "t", set(), {"t"}, None),
    ],
)
def test_前の年の最後の球団を記録か手で書いたものから決める(
    given: str | None, next_team: str, last: set[str], before: set[str], expected: str | None
) -> None:
    assert last_team_of(given, next_team, last=last, before=before) == expected


def test_前の年の最後の球団が決まらなければ止まる() -> None:
    with pytest.raises(ValueError, match="要る"):
        last_team_of(None, "g", last=set(), before={"t"})
    with pytest.raises(ValueError, match="記録と違う"):
        last_team_of(OUTSIDE, "g", last={"t"}, before=set())


def test_キーマンの増える勝ちは出られる割合で縮めた見込みとの差にする() -> None:
    half = replace(BATTER, available=0.5)
    assert key_player_gain(half, 5) == pytest.approx(5 - projected_war(BATTER) / 2)
