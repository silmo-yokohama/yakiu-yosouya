# 仕様: PRC-backfill, PRC-stop
# 設計: ARC-services, DAT-past
from datetime import timedelta

import pytest

from tests.samples import DAY, TEAMS, MemoryDatabase, pitchers_html, schedule_html, schedule_row
from yakiu.domain.duels import Ledger, PitcherYear
from yakiu.domain.source import Source
from yakiu.jobs.backfill import Season
from yakiu.jobs.duels import YEARS, collect_duels
from yakiu.jobs.ingest import StoppedError
from yakiu.sources.fetch import PageLimitError
from yakiu.sources.npb_pitchers import pitchers_path
from yakiu.sources.npb_schedule import schedule_path
from yakiu.sources.page import PageError
from yakiu.store.duels import load_ledger
from yakiu.store.switches import set_enabled

SEASON = Season(2031, range(5, 6), 3, DAY)


class World:
    """架空の取得元。limit 枚まで取れる。"""

    def __init__(self, limit: int = 9) -> None:
        self.database = MemoryDatabase()
        set_enabled(self.database, Source.NPB, enabled=True)
        self.limit = limit
        self.asked: list[str] = []
        rows = [
            schedule_row(DAY, 1, (2, 1), decided=("見本", "架空")),
            schedule_row(DAY + timedelta(days=1), 2, (0, 3), decided=("架空", "見本")),
            # 引き分けは責任投手がいない。失敗にせず、誰にも数えない
            schedule_row(DAY + timedelta(days=2), 3, (1, 1)),
            # 公式戦のあとの試合は数えない
            schedule_row(DAY + timedelta(days=3), 4, (1, 0), decided=("見本", "架空")),
        ]
        self.site = {schedule_path(DAY): schedule_html(*rows)}
        for (name, team), pitcher in zip(TEAMS.items(), ("見本 太郎", "架空 一郎"), strict=True):
            self.site[pitchers_path(2031, team)] = pitchers_html(name, (pitcher, 1, 1))

    def page(self, path: str) -> str:
        if len(self.asked) >= self.limit:
            raise PageLimitError
        self.asked.append(path)
        return self.site[path]

    def collect(self) -> int:
        return collect_duels(self.database, self.page, [SEASON], teams=TEAMS)


def test_集める年は仕様のとおり() -> None:
    assert [x.year for x in YEARS] == [2023, 2024, 2025, 2026]
    assert {x.games for x in YEARS} == {858}


def test_公式戦だけを数えて残し次は取りに行かない() -> None:
    world = World()
    assert world.collect() == 0
    home, visitor = TEAMS.values()
    found = load_ledger(world.database)
    assert found.years == (
        PitcherYear(2031, home, "見本 太郎", sure=True),
        PitcherYear(2031, visitor, "架空 一郎", sure=True),
    )
    assert [(x.won, x.winner, x.loser) for x in found.games] == [
        (home, "見本 太郎", "架空 一郎"),
        (visitor, "架空 一郎", "見本 太郎"),
        ("", "", ""),
    ]
    assert len(world.asked) == 3
    assert world.collect() == 0
    assert len(world.asked) == 3


def test_枚数に届いたらその年は残さず次の回に回す() -> None:
    world = World(limit=2)
    assert world.collect() == 1
    assert load_ledger(world.database) == Ledger()
    world.limit = 9
    assert world.collect() == 0


def test_合計と合わない投手に印を付けて残す() -> None:
    world = World()
    (name, team), _ = TEAMS.items()
    world.site[pitchers_path(2031, team)] = pitchers_html(name, ("見本 太郎", 5, 1))
    world.collect()
    years = load_ledger(world.database).years
    assert [x.sure for x in years if x.team == team] == [False]


def test_責任投手を読めなければ失敗してその年を残さない() -> None:
    world = World()
    path = schedule_path(DAY)
    world.site[path] = world.site[path].replace("勝：", "勝利 ")
    with pytest.raises(PageError, match="責任投手"):
        world.collect()
    assert load_ledger(world.database) == Ledger()


def test_スイッチが切れていれば取りに行かない() -> None:
    world = World()
    set_enabled(world.database, Source.NPB, enabled=False)
    with pytest.raises(StoppedError):
        world.collect()
    assert world.asked == []
