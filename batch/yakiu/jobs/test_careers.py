# 仕様: PRC-materials, PRC-stop
# 設計: ARC-services, DAT-careers
from collections.abc import Callable
from datetime import date, timedelta

import pytest

from tests.samples import MemoryDatabase, player_html
from yakiu.domain.source import Source
from yakiu.jobs.careers import PLAYERS_A_DAY, RETRY_DAYS, collect_careers
from yakiu.jobs.ingest import StoppedError
from yakiu.sources.fetch import FetchError, PageLimitError
from yakiu.store.careers import load_careers
from yakiu.store.switches import set_enabled

DAY = date(2031, 4, 1)


class World:
    """架空の取得元。"""

    def __init__(self) -> None:
        self.database = MemoryDatabase()
        set_enabled(self.database, Source.NPB, enabled=True)
        self.asked: list[str] = []
        self.told: list[str] = []
        # 形の違うページを返す選手
        self.broken = ""
        # ページがない選手と、断られる選手
        self.missing = ""
        self.refused = ""

    def open_pages(self, limit: int) -> Callable[[str], str]:
        end = len(self.asked) + limit

        def page(path: str) -> str:
            if len(self.asked) >= end:
                raise PageLimitError
            player = path.removeprefix("/bis/players/").removesuffix(".html")
            self.asked.append(player)
            if player in (self.missing, self.refused):
                message = "架空の失敗"
                raise FetchError(message, 404 if player == self.missing else 403)
            if player == self.broken:
                return "<p>形の違うページ</p>"
            return player_html("2020年ドラフト2位", (2021, "千葉ロッテ"))

        return page

    def collect(self, *players: str, day: date = DAY) -> int:
        return collect_careers(self.database, self.open_pages, players, day, self.told.append)


def test_渡した順に読み一度読んだ選手は読み直さない() -> None:
    world = World()
    assert world.collect("2", "1", "2") == 0
    assert world.asked == ["2", "1"]
    assert {x.read_on for x in load_careers(world.database).values()} == {DAY}
    assert world.collect("2", "3") == 0
    assert world.asked == ["2", "1", "3"]


def test_同じ日に何度動かしても1日の人数で止め残りは次の日に回す() -> None:
    world = World()
    players = [str(x) for x in range(PLAYERS_A_DAY + 3)]
    assert world.collect(*players[:5]) == 0
    assert world.collect(*players) == 3
    assert world.collect(*players) == 3
    assert len(world.asked) == PLAYERS_A_DAY
    assert world.collect(*players, day=DAY + timedelta(days=1)) == 0


def test_読めない選手は知らせて次へ進み日を置いて読み直す() -> None:
    world = World()
    world.broken, world.missing = "1", "2"
    assert world.collect("1", "2", "3") == 0
    assert {x for x, y in load_careers(world.database).items() if y.readable} == {"3"}
    assert [x.split(":")[0] for x in world.told] == ["1", "2"]
    world.broken = ""
    assert world.collect("1", day=DAY + timedelta(days=RETRY_DAYS - 1)) == 0
    assert world.asked == ["1", "2", "3"]
    world.collect("1", day=DAY + timedelta(days=RETRY_DAYS))
    assert load_careers(world.database)["1"].readable


def test_読めない選手がいても1日の人数を超えて読まない() -> None:
    world = World()
    world.broken = "0"
    players = [str(x) for x in range(PLAYERS_A_DAY + 3)]
    assert world.collect(*players) == 3
    assert world.collect(*players) == 3
    assert len(world.asked) == PLAYERS_A_DAY


def test_断られたらそこで止め次の選手へ進まない() -> None:
    world = World()
    world.refused = "1"
    with pytest.raises(FetchError):
        world.collect("1", "2")
    assert world.asked == ["1"]
    assert load_careers(world.database) == {}


def test_スイッチが切れていれば取りに行かない() -> None:
    world = World()
    set_enabled(world.database, Source.NPB, enabled=False)
    with pytest.raises(StoppedError):
        world.collect("1")
    assert world.asked == []
