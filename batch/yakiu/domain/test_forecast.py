# 仕様: PRC-estimate, PRC-dh, PRC-trouble
from dataclasses import replace
from datetime import date

import pytest

from tests.records import pitching, record
from yakiu.domain.estimate import Material, Sample
from yakiu.domain.forecast import Settings, book_of, forecast
from yakiu.domain.game import DayPlan, GameKey, GameRecord, Side, Starter
from yakiu.domain.season import FILL_GAMES, Season, season_of
from yakiu.domain.teams import League

LEAGUES = {
    "t": League.CENTRAL,
    "g": League.CENTRAL,
    "h": League.PACIFIC,
    "f": League.PACIFIC,
}


def plan(
    home: str = "t", visitor: str = "g", players: tuple[str | None, str | None] = ("甲", "乙")
) -> DayPlan:
    key = GameKey(date(2031, 9, 1), home, visitor, 20)
    starters = tuple(
        Starter(key.game_id, side, "見本", player)
        for side, player in zip((Side.HOME, Side.VISITOR), players, strict=True)
    )
    return DayPlan(key, "見本", starters)


def season(games: int, score: tuple[int, int] = (5, 3)) -> list[GameRecord]:
    """阪神対巨人を、球場を入れ替えながら繰り返す。阪神が score の前の数を取る。"""
    back = (score[1], score[0])
    return [
        record(x, "t", "g", score, starters=("甲", "乙"))
        if x % 2 == 0
        else record(x, "g", "t", back, starters=("乙", "甲"))
        for x in range(games)
    ]


def test_前の日までの平均から得点の見込みを出す() -> None:
    found = forecast(plan(), book_of(season(40), LEAGUES))
    assert found
    parts = {x.material: x for x in found.estimate.parts}
    assert found.estimate.base == 4
    # 打線は平均より1点ずつ多い、少ない。半分にした差は1点なので、上限の0.8点で止まる。
    # 守りも平均より1点ずつ違う。先発が降りたあとの3回ぶんの半分は、差が3分の1点なので、上限の0.2点
    assert parts[Material.TEAM].home == pytest.approx(0.5)
    assert parts[Material.TEAM].visitor == pytest.approx(-0.5)
    # 6回で3点の甲は平均の112.5%、5点の乙は187.5%。4点 × 差 × 6/9 × 50% の差は1点なので、
    # 2人の真ん中（3分の2点）を変えずに、差だけを上限の0.5点にする
    assert parts[Material.STARTER].home == pytest.approx(2 / 3 + 0.25)
    assert parts[Material.STARTER].visitor == pytest.approx(2 / 3 - 0.25)
    assert found.estimate.home - found.estimate.visitor == pytest.approx(1.7)
    assert found.odds.chance.favorite is Side.HOME
    assert not found.includes_last_season


def test_開幕してすぐは昨季の成績を混ぜる() -> None:
    last = season_of(season(140))
    opening = forecast(plan(), book_of([], LEAGUES, last))
    assert opening
    assert opening.includes_last_season
    assert opening.estimate.base == 4
    ready = forecast(plan(), book_of(season(FILL_GAMES), LEAGUES, last))
    assert ready
    assert not ready.includes_last_season
    almost = forecast(plan(), book_of(season(FILL_GAMES - 1), LEAGUES, last))
    assert almost
    assert almost.includes_last_season


def test_先発が分からない試合は計算しない() -> None:
    book = book_of(season(40), LEAGUES)
    assert forecast(plan(players=("甲", None)), book) is None
    assert forecast(DayPlan(plan().key, "見本"), book) is None


def test_成績のない先発はリーグ平均とみなす() -> None:
    found = forecast(plan(players=("新人", "新人2")), book_of(season(40), LEAGUES))
    assert found
    assert (found.estimate.parts[1].home, found.estimate.parts[1].visitor) == (0, 0)


def test_記録が1つもなければ計算しない() -> None:
    assert forecast(plan(), book_of([], LEAGUES)) is None
    assert forecast(plan("h", "f"), book_of(season(40), LEAGUES)) is None


def test_交流戦は両方のリーグの平均の間から始める() -> None:
    games = [*season(40), *(record(x, "h", "f", (3, 3)) for x in range(40))]
    found = forecast(plan("t", "h"), book_of(games, LEAGUES))
    assert found
    assert found.estimate.base == pytest.approx(3.5)


def test_FIPを渡すと失点率の代わりに使う() -> None:
    settings = Settings(last_fip={"甲": Sample(90, 100)})
    found = forecast(plan(), book_of(season(40), LEAGUES), settings)
    assert found
    # 4点 × 10% × 9回のうち6回 × 50%。FIP- のない乙は、リーグ平均
    assert found.estimate.parts[1].visitor == pytest.approx(-4 * 0.1 * 6 / 9 * 0.5)
    assert found.estimate.parts[1].home == 0
    assert found.includes_last_season
    # その日の朝までの今季の FIP- が100回ぶんあれば、昨季は使わない
    today = book_of(season(40), LEAGUES, fip={"甲": Sample(80, 100)})
    now = forecast(plan(), today, settings)
    assert now
    assert now.estimate.parts[1].visitor == pytest.approx(-4 * 0.2 * 6 / 9 * 0.5)
    assert not now.includes_last_season


def test_欠場の差を渡すと点に入る() -> None:
    book = book_of(season(40), LEAGUES)
    found = forecast(plan(), book, absences={Side.HOME: -4 / 143})
    assert found
    assert found.estimate.parts[3].home == pytest.approx(-0.13986, abs=1e-5)


def test_先発だけが昨季の成績を使うときも昨季を含むと分かる() -> None:
    # チームは40試合。甲は今季3登板、乙は今季が初めてで昨季の記録がない
    games = [
        record(x, "t", "g", (5, 3), starters=("甲", "乙") if x < 3 else (f"ほか{x}", f"別{x}"))
        for x in range(40)
    ]
    last = season_of([record(x, "t", "c", (5, 3), starters=("甲", "丙")) for x in range(30)])
    found = forecast(plan(), book_of(games, LEAGUES | {"c": League.CENTRAL}, last))
    assert found
    assert found.includes_last_season
    other = forecast(plan(players=("乙", "乙")), book_of(games, LEAGUES, last_without_c(last)))
    assert other
    assert not other.includes_last_season


def last_without_c(last: Season) -> Season:
    return Season({team: x for team, x in last.teams.items() if team != "c"}, last.pitchers)


def test_救援を足すと100回を超える先発も昨季を含むと分かる() -> None:
    last = season_of(season(40))
    for starts, expected in ((16, True), (17, False)):
        # 先発は1試合6回。ほかの試合では、甲が救援で3回ずつ投げる
        games = season(starts)
        for x in range(starts, 40):
            other = record(x, "t", "g", (5, 3), starters=("ほか", "別"))
            relief = pitching(Side.HOME, 3, "甲", 9, 0)
            games.append(replace(other, pitching=(*other.pitching, relief)))
        found = forecast(plan(players=("甲", "新人")), book_of(games, LEAGUES, last))
        assert found
        assert found.includes_last_season is expected


def test_先発は同じリーグの同じ年の平均と比べる() -> None:
    # 今季のセは3点ずつ、パと、昨季の両リーグは6点ずつ。どの投手も、自分のリーグと年では平均
    def even(home: str, visitor: str, runs: int, games: int) -> list[GameRecord]:
        names = (f"{home}先発", f"{visitor}先発")
        return [record(x, home, visitor, (runs, runs), starters=names) for x in range(games)]

    this = [*even("t", "g", 3, 40), *even("h", "f", 6, 40)]
    last = season_of([*even("t", "g", 6, 140), *even("h", "f", 6, 140)])
    book = book_of(this, LEAGUES, last)
    for home, visitor in (("t", "g"), ("h", "f")):
        found = forecast(plan(home, visitor, (f"{home}先発", f"{visitor}先発")), book)
        assert found
        # 見本の先発は6回で全部の失点を取られるので、どの年もどのリーグも平均の1.5倍になる
        expected = found.estimate.base * 0.5 * 6 / 9 * 0.5
        assert found.estimate.parts[1].home == pytest.approx(expected)
        assert found.estimate.parts[1].visitor == pytest.approx(expected)


def test_得点の見込みが0点以下になる試合は計算しない() -> None:
    book = book_of(season(40), LEAGUES)
    assert forecast(plan(), book, absences={Side.HOME: -2, Side.VISITOR: -2}) is None
