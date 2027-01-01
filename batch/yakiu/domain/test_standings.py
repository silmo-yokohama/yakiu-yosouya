# 仕様: PRC-standings, SCR-top
from datetime import timedelta
from fractions import Fraction

import pytest

from tests.records import OPENING, record
from yakiu.domain.game import Competition, GameRecord, Status
from yakiu.domain.standings import (
    Outcome,
    Row,
    decided_ranks,
    results_of,
    savings_line,
    standings,
)
from yakiu.domain.teams import League

W, L, D = Outcome.WIN, Outcome.LOSS, Outcome.DRAW
LAST = ("t", "g", "db", "c", "s", "d")


def table(
    *games: GameRecord, last: tuple[str, ...] = LAST, league: League = League.CENTRAL
) -> tuple[Row, ...]:
    return standings(results_of(games), last, league)


def won(offset: int, winner: str, loser: str) -> GameRecord:
    return record(offset, winner, loser, (1, 0))


def row(team: str, wins: int, losses: int, draws: int = 0) -> Row:
    return Row(team, wins, losses, draws, Fraction(0), ())


def test_引き分けを除いた勝率の順に並べ首位との差を出す() -> None:
    rows = table(
        won(0, "g", "t"),
        won(1, "g", "t"),
        won(2, "t", "g"),
        record(0, "db", "c", (2, 2)),
        won(1, "db", "c"),
    )
    assert [(x.team, x.wins, x.losses, x.draws, x.gap) for x in rows[:2]] == [
        ("db", 1, 0, 1, Fraction(0)),
        # 貯金は首位と同じ1なので、勝率で負けても差は0
        ("g", 2, 1, 0, Fraction(0)),
    ]
    assert [(x.team, x.gap) for x in rows if x.team in ("t", "c")] == [
        ("t", Fraction(1)),
        ("c", Fraction(1)),
    ]


def test_試合がなければ前の年の順位で全部0() -> None:
    rows = table()
    assert [x.team for x in rows] == list(LAST)
    for x in rows:
        assert (x.games, x.savings, x.recent) == (0, 0, ())
        assert x.rate == x.gap == 0


def test_直近5試合は古い順で新しいほうから5つ() -> None:
    games = [won(0, "t", "g"), won(1, "g", "t"), record(2, "t", "g", (1, 1))]
    games += [won(3, "t", "g"), won(4, "t", "g"), won(5, "g", "t")]
    (tigers,) = (x for x in table(*games) if x.team == "t")
    assert tigers.recent == (L, D, W, W, L)


def test_続きをやった試合は終わった日で並べる() -> None:
    games = [record(0, "t", "g", (1, 0), ended=5), won(1, "g", "t")]
    assert [x.outcome for x in results_of(games)["t"]] == [L, W]


def test_クライマックスと日本シリーズと中止は入れない() -> None:
    games = [
        record(0, "t", "g", (1, 0), competition=Competition.CLIMAX),
        record(1, "t", "h", (1, 0), competition=Competition.JAPAN_SERIES),
        record(2, "t", "g", None, status=Status.CANCELLED),
    ]
    assert results_of(games) == {}


def test_勝率が同じならセは勝利数が多いほうが上() -> None:
    games = [won(0, "g", "d"), won(1, "g", "d"), won(2, "s", "g"), won(3, "s", "g")]
    games += [won(4, "t", "d"), won(5, "d", "t")]
    rows = table(*games)
    # 巨人と阪神がどちらも5割で、巨人は2勝、阪神は1勝
    assert [x.team for x in rows if x.team in ("t", "g")] == ["g", "t"]


def test_勝率が同じならパは直接の対戦でまさるほうが上() -> None:
    last = ("h", "f", "b", "e", "l", "m")
    games = [won(0, "h", "m"), won(1, "h", "m"), won(2, "f", "h"), won(3, "f", "h")]
    games += [won(4, "m", "f"), won(5, "m", "f")]
    games += [won(6, "l", "h"), won(7, "h", "l")]
    games += [won(8, "l", "f")]
    games += [record(9, "f", "t", (1, 0), competition=Competition.INTERLEAGUE)]
    rows = table(*games, last=last, league=League.PACIFIC)
    # 5割で並ぶのは h（3勝3敗）、f（3勝3敗）、m（2勝2敗）。3球団の対戦はどれも2勝2敗なので、
    # 次に、交流戦を除くリーグの勝率で比べる。h と m が5割、f が2勝3敗
    assert [x.team for x in rows if x.team in ("h", "f", "m")] == ["h", "m", "f"]
    two = [won(0, "b", "e"), won(1, "e", "l"), won(2, "l", "b")]
    two += [won(3, "b", "e"), won(4, "e", "l"), won(5, "l", "b"), won(6, "e", "h")]
    two += [won(7, "h", "b"), won(8, "b", "h"), won(9, "m", "e")]
    order = [x.team for x in table(*two, last=last, league=League.PACIFIC)]
    assert order.index("b") < order.index("e")


def test_全部同じなら前の年の順位() -> None:
    games = [won(0, "s", "d"), won(1, "d", "s")]
    assert [x.team for x in table(*games) if x.team in ("s", "d")] == ["s", "d"]


def test_貯金は試合のあった日ごとに出す() -> None:
    games = [won(0, "t", "g"), won(1, "t", "g"), record(2, "t", "g", (0, 0)), won(4, "g", "t")]
    days = [OPENING + timedelta(days=x) for x in (0, 1, 2, 4)]
    assert savings_line(results_of(games)["t"]) == tuple(zip(days, (1, 2, 2, 1), strict=True))
    assert savings_line(()) == ()


def test_残り全部負けても上回れるときだけ優勝が決まる() -> None:
    # 10試合制で残り2試合。首位は全部負けて7勝3敗、2位は全部勝って6勝4敗
    rows = [row("t", 7, 1), row("g", 4, 4)]
    assert decided_ranks(rows, 10) == {"t": 1, "g": 2}


def test_勝率が並ぶ余地があるうちは決まったと言わない() -> None:
    rows = [row("t", 6, 2), row("g", 4, 4)]
    assert decided_ranks(rows, 10) == {}


def test_引き分けがあると勝率の差で先に決まる() -> None:
    # 全部負けて6勝3敗1分け（.667）、相手は全部勝って6勝4敗（.600）
    rows = [row("t", 6, 1, 1), row("g", 4, 4)]
    assert decided_ranks(rows, 10) == {"t": 1, "g": 2}


def test_優勝が決まる前に最下位だけが決まることもある() -> None:
    rows = [row("t", 5, 3), row("g", 5, 3), row("d", 0, 8)]
    assert decided_ranks(rows, 10) == {"d": 3}


def test_全日程が終われば並んだ順位も決まる() -> None:
    rows = [row("t", 5, 5), row("g", 5, 5)]
    assert decided_ranks(rows, 10) == {"t": 1, "g": 2}


def test_並んだ2球団がどちらも終えていれば残りがある球団を待たずに決まる() -> None:
    rows = [row("t", 6, 4), row("g", 6, 4), row("d", 1, 8)]
    assert decided_ranks(rows, 10) == {"t": 1, "g": 2, "d": 3}
    # 残りのある球団が同じ勝率で並びうるうちは、決まらない
    rows = [row("t", 6, 4), row("g", 6, 4), row("d", 5, 4)]
    assert decided_ranks(rows, 10) == {}


def test_残り試合を打ち切ったら表の順で決まる() -> None:
    rows = [row("t", 5, 3), row("g", 5, 3)]
    assert decided_ranks(rows, 10) == {}
    assert decided_ranks(rows, 10, over=True) == {"t": 1, "g": 2}


@pytest.mark.parametrize("last", [(), LAST[:5], (*LAST[:5], "h"), (*LAST, "t")])
def test_前の年の順位にリーグの球団がそろっていなければ止める(last: tuple[str, ...]) -> None:
    with pytest.raises(ValueError, match="前の年の順位"):
        table(last=last)
