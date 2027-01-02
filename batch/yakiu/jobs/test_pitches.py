# 仕様: PRC-pitches, PRC-stop
# 設計: DAT-pages
import json
from collections.abc import Sequence
from dataclasses import replace
from datetime import date, timedelta

import pytest

from tests.records import OPENING, batting, nine, pitching, record
from tests.samples import MemoryDatabase, navi_at_bat_html, navi_week_html
from yakiu.domain.game import GameRecord, InningRuns, Kind, PlateAppearance, Side
from yakiu.domain.pitches import Pitch
from yakiu.domain.source import Source
from yakiu.jobs.pitches import PAGES_A_DAY, Taken, known_pitches, pitches_from, take_pitches
from yakiu.sources.fetch import FetchError, PageLimitError
from yakiu.sources.sportsnavi import NOT_FOUND_PAGE, week_path
from yakiu.store.pages import Page, State, page_of, save_page, states_on
from yakiu.store.switches import set_enabled

TODAY = OPENING + timedelta(days=30)
TOMORROW = TODAY + timedelta(days=1)
ROBOTS = "/robots.txt"
SCHEDULE = week_path(OPENING)
# 7回裏の1人目と、3回表の3人
DECIDING = "/npb/game/101/score?index=0720100"
STRUCK = [f"/npb/game/101/score?index=0310{x}00" for x in (1, 2, 3)]
FAST = ("ストレート", "150km/h")


def _game() -> GameRecord:
    """7回裏の本塁打で決まり、3回表が三者連続三振だった試合。"""
    homer = PlateAppearance(Side.HOME, 1, 7, 1, "選手1", "投手乙", Kind.HOME_RUN, "", 1)
    struck = tuple(
        PlateAppearance(Side.VISITOR, i, 3, i, f"選手{i}", "投手甲", Kind.STRIKEOUT, "", 0)
        for i in (1, 2, 3)
    )
    return replace(
        record(0, "db", "c", (1, 0), lines=batting(Side.HOME, nine()), plays=(homer, *struck)),
        innings=(InningRuns(Side.HOME, 7, 1),),
        pitching=(
            pitching(Side.HOME, 1, "投手甲", 27, 0),
            pitching(Side.VISITOR, 1, "投手乙", 24, 1),
        ),
    )


class Navi:
    """架空のスポーツナビ。"""

    def __init__(self) -> None:
        self.database = MemoryDatabase()
        set_enabled(self.database, Source.SPORTSNAVI, enabled=True)
        self.asked: list[str] = []
        self.location = ""
        self.pages: dict[str, str | int] = {
            ROBOTS: "User-agent: *\nDisallow: /private/",
            SCHEDULE: navi_week_html(OPENING, (101, "DeNA", "広島")),
            DECIDING: navi_at_bat_html("選手1", "投手乙", FAST, FAST),
            **{
                x: navi_at_bat_html(f"選手{i}", "投手甲", FAST, FAST, FAST)
                for i, x in enumerate(STRUCK, 1)
            },
        }

    def fetch(self, path: str) -> str:
        self.asked.append(path)
        page = self.pages[path]
        if isinstance(page, int):
            message = f"{path} が {page} を返した"
            raise FetchError(message, page, self.location)
        return page

    def take(self, today: date = TODAY, games: Sequence[GameRecord] = ()) -> Taken:
        return take_pitches(self.database, self.fetch, games or [_game()], today)


def test_決勝点の打席を先に読み三者三振の回は順に読む() -> None:
    navi = Navi()
    assert navi.take() == Taken(pages=6, at_bats=4)
    assert navi.asked == [ROBOTS, SCHEDULE, DECIDING, *STRUCK]
    page = page_of(navi.database, Source.SPORTSNAVI, DECIDING)
    assert page
    assert pitches_from(page) == (Pitch("ストレート", 150),) * 2


def test_読んである打席を返しスイッチを切れば返さない() -> None:
    navi = Navi()
    game = _game()
    assert known_pitches(navi.database, game) == {}
    navi.take()
    found = known_pitches(navi.database, game)
    assert [(x.play.inning, x.order, len(y)) for x, y in found.items()] == [
        (7, 1, 2),
        *((3, i, 3) for i in (1, 2, 3)),
    ]
    set_enabled(navi.database, Source.SPORTSNAVI, enabled=False)
    assert known_pitches(navi.database, game) == {}


@pytest.mark.parametrize(
    "week",
    ["", "{", "[]", "{}", json.dumps({str(OPENING): {"g-t": "101"}})],
    ids=["消した", "壊れた", "違う形", "日なし", "別の試合"],
)
def test_日程に試合の番号がなければ打席を返さない(week: str) -> None:
    navi = Navi()
    navi.take()
    save_page(navi.database, Source.SPORTSNAVI, SCHEDULE, TOMORROW, Page(State.READ, week))
    assert known_pitches(navi.database, _game()) == {}


@pytest.mark.parametrize("found", ["[{", '[{"ball": "x"}]', "1"])
def test_読めない形で残った打席は使わない(found: str) -> None:
    assert pitches_from(Page(State.READ, found)) is None


def test_一度読んだページはもう読まない() -> None:
    navi = Navi()
    navi.take()
    navi.asked.clear()
    assert navi.take() == Taken()
    assert navi.take(TOMORROW) == Taken()
    assert navi.asked == []


def test_4球以上の三振が出たら続きを読まない() -> None:
    navi = Navi()
    navi.pages[STRUCK[0]] = navi_at_bat_html("選手1", "投手甲", FAST, FAST, FAST, FAST)
    assert navi.take() == Taken(pages=4, at_bats=2)
    navi.asked.clear()
    assert navi.take() == Taken()
    assert navi.asked == []


def test_スイッチが切れていれば1枚も読まない() -> None:
    navi = Navi()
    set_enabled(navi.database, Source.SPORTSNAVI, enabled=False)
    set_enabled(navi.database, Source.NPB, enabled=True)
    assert navi.take() == Taken(stopped="スイッチが切れている")
    assert navi.asked == []


def test_1日の枚数で止め次の日に続きを読む() -> None:
    navi = Navi()
    for number in range(PAGES_A_DAY - 3):
        save_page(navi.database, Source.SPORTSNAVI, f"/{number}", TODAY, Page(State.READ, ""))
    assert navi.take() == Taken(pages=3, at_bats=1, stopped="今日の枚数を読み終えた")
    assert navi.take() == Taken(stopped="今日の枚数を読み終えた")
    assert len(states_on(navi.database, Source.SPORTSNAVI, TODAY)) == PAGES_A_DAY
    navi.asked.clear()
    assert navi.take(TOMORROW) == Taken(pages=4, at_bats=3)
    # 決まりは変わるので、robots.txt だけは次の日に読み直す
    assert navi.asked == [ROBOTS, *STRUCK]


@pytest.mark.parametrize("path", [ROBOTS, SCHEDULE, DECIDING])
@pytest.mark.parametrize("status", [401, 403, 429, 451])
def test_断られたらスイッチを入れ直すまで読まない(path: str, status: int) -> None:
    navi = Navi()
    navi.pages[path] = status
    taken = navi.take()
    assert (taken.stopped, taken.alarming) == ("断られた", True)
    assert navi.asked[-1] == path
    navi.asked.clear()
    # 2回目からは知らせない
    assert not navi.take().alarming
    assert not navi.take(TOMORROW).alarming
    assert navi.asked == []


@pytest.mark.parametrize("page", [500, 404, 301, "<p>架空の見本</p>"])
def test_読めなければその日は止め次の日も同じページは読まない(page: str | int) -> None:
    navi = Navi()
    navi.pages[DECIDING] = page
    taken = navi.take()
    assert taken.alarming
    assert taken.at_bats == 0
    navi.asked.clear()
    assert navi.take().stopped
    assert navi.asked == []
    assert navi.take(TOMORROW).at_bats == 3
    assert DECIDING not in navi.asked


@pytest.mark.parametrize(
    ("status", "location", "at_bats"),
    [
        (404, "", 4),
        (307, NOT_FOUND_PAGE, 4),
        (307, "https://example.com/robots.txt", 0),
        (500, "", 0),
    ],
)
def test_robotsがないと分かったときだけ読む(status: int, location: str, at_bats: int) -> None:
    navi = Navi()
    navi.pages[ROBOTS], navi.location = status, location
    assert navi.take().at_bats == at_bats


def test_robotsが断っていれば読まない() -> None:
    navi = Navi()
    navi.pages[ROBOTS] = "User-agent: *\nDisallow: /npb/game/"
    taken = navi.take()
    assert (taken.stopped, taken.alarming) == ("robots.txt が断っている", True)
    assert navi.asked == [ROBOTS, SCHEDULE]


@pytest.mark.parametrize(
    "html",
    [
        navi_at_bat_html("別の人", "投手乙", FAST),
        navi_at_bat_html("選手1", "別の人", FAST),
        # 打席の途中までのページ
        navi_at_bat_html("選手1", "投手乙", FAST, last="ボール"),
    ],
)
def test_NPB公式と違う打席は使わずほかの打席は続ける(html: str) -> None:
    navi = Navi()
    navi.pages[DECIDING] = html
    assert navi.take() == Taken(pages=6, at_bats=3, different=1)
    page = page_of(navi.database, Source.SPORTSNAVI, DECIDING)
    assert page == Page(State.DIFFERENT, "")
    assert pitches_from(page) is None


def test_2球で三振したという記録は使わない() -> None:
    navi = Navi()
    navi.pages[STRUCK[0]] = navi_at_bat_html("選手1", "投手甲", FAST, FAST)
    assert navi.take() == Taken(pages=4, at_bats=1, different=1)


def test_日程にない試合は飛ばす() -> None:
    navi = Navi()
    navi.pages[SCHEDULE] = navi_week_html(OPENING, (102, "巨人", "阪神"))
    assert navi.take() == Taken(pages=2)


def test_決勝点の打席を全部の試合で先に読む() -> None:
    struck = _game().plays[1:]
    other = replace(record(1, "g", "t", (0, 0), plays=struck), pitching=_game().pitching)
    other = replace(other, key=replace(other.key, game_date=OPENING), batting=_game().batting)
    navi = Navi()
    navi.pages[SCHEDULE] = navi_week_html(OPENING, (101, "DeNA", "広島"), (102, "巨人", "阪神"))
    for number in range(PAGES_A_DAY - 3):
        save_page(navi.database, Source.SPORTSNAVI, f"/{number}", TODAY, Page(State.READ, ""))
    navi.take(games=[other, _game()])
    assert navi.asked == [ROBOTS, SCHEDULE, DECIDING]


def test_robotsを読む途中で打ち切られた日はもう読まず次の日に読み直す() -> None:
    navi = Navi()
    save_page(navi.database, Source.SPORTSNAVI, ROBOTS, TODAY, Page(State.READING, ""))
    taken = navi.take()
    assert taken.stopped
    assert not taken.alarming
    assert navi.asked == []
    assert navi.take(TOMORROW).at_bats == 4
    assert navi.asked[0] == ROBOTS


def test_robotsは本文ではなく決まりだけを残す() -> None:
    navi = Navi()
    navi.take()
    page = page_of(navi.database, Source.SPORTSNAVI, ROBOTS)
    assert page == Page(State.READ, '[[false, "/private/"]]')


def test_日程を読めなかった週は次の日に止めたわけを返す() -> None:
    navi = Navi()
    navi.pages[SCHEDULE] = 500
    assert navi.take().alarming
    navi.asked.clear()
    taken = navi.take(TOMORROW)
    assert "日程" in taken.stopped
    assert not taken.alarming
    assert navi.asked == []


def test_窓口の枚数を使い切っても失敗にしない() -> None:
    def full(_: str) -> str:
        message = "20枚まで取った"
        raise PageLimitError(message)

    navi = Navi()
    taken = take_pitches(navi.database, full, [_game()], TODAY)
    assert (taken.stopped, taken.alarming) == ("20枚まで取った", False)
