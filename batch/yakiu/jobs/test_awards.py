# 仕様: PRC-backfill, PRC-stop
# 設計: ARC-services, DAT-awards
import pytest

from tests.samples import MemoryDatabase, award_html, awards_html
from yakiu.domain.source import Source
from yakiu.jobs.awards import AWARD_YEARS, collect_awards
from yakiu.jobs.ingest import StoppedError
from yakiu.sources.fetch import PageLimitError
from yakiu.sources.page import PageError
from yakiu.store.awards import load_awards
from yakiu.store.switches import set_enabled


class World:
    """架空の取得元。limit 枚まで取れる。"""

    def __init__(self, limit: int) -> None:
        self.database = MemoryDatabase()
        set_enabled(self.database, Source.NPB, enabled=True)
        self.limit = limit
        self.asked: list[str] = []
        # 形の違うページを返す住所
        self.broken = ""

    def page(self, path: str) -> str:
        if len(self.asked) >= self.limit:
            raise PageLimitError
        self.asked.append(path)
        if path == self.broken:
            return "<p>形の違うページ</p>"
        return awards_html(int(path.split("/")[2]), award_html(str(len(self.asked)), "見本賞"))


def test_集める年は仕様のとおり() -> None:
    assert list(AWARD_YEARS) == list(range(2026, 2016, -1))


def test_2つのリーグがそろった年だけ残し続きは次の回に回す() -> None:
    world = World(limit=3)
    assert collect_awards(world.database, world.page, [2031, 2030]) == 1
    assert [(x.season, x.player_id) for x in load_awards(world.database)] == [
        (2031, "1"),
        (2031, "2"),
    ]
    world.limit = 9
    assert collect_awards(world.database, world.page, [2031, 2030]) == 0
    assert {x.season for x in load_awards(world.database)} == {2030, 2031}
    assert world.asked[:2] == ["/award/2031/cl.html", "/award/2031/pl.html"]
    assert len(world.asked) == 5
    assert collect_awards(world.database, world.page, [2031, 2030]) == 0
    assert len(world.asked) == 5


def test_読めない年で止まり片方のリーグだけの年は残さない() -> None:
    world = World(limit=9)
    world.broken = "/award/2030/pl.html"
    with pytest.raises(PageError):
        collect_awards(world.database, world.page, [2031, 2030, 2029])
    assert {x.season for x in load_awards(world.database)} == {2031}
    assert world.asked[-1] == world.broken


def test_スイッチが切れていれば取りに行かない() -> None:
    world = World(limit=9)
    set_enabled(world.database, Source.NPB, enabled=False)
    with pytest.raises(StoppedError):
        collect_awards(world.database, world.page, [2031])
    assert world.asked == []
