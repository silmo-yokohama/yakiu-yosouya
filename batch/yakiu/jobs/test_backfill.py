# 仕様: PRC-backfill, PRC-stop
# 設計: ARC-services, DAT-games
from collections.abc import Callable
from datetime import date, timedelta

import pytest

from tests.samples import DAY, TEAMS, MemoryDatabase, home_win, schedule_html, schedule_row
from yakiu.jobs.backfill import (
    LAST_SEASON,
    PAGES_A_DAY,
    Library,
    Progress,
    RefusedTodayError,
    Season,
    SeasonError,
    collect,
    tell_new_problems,
)
from yakiu.jobs.ingest import Outcome, StoppedError
from yakiu.sources.fetch import FetchError
from yakiu.store.games import final_scores, finished_between
from yakiu.store.switches import Source, set_enabled

TODAY = date(2032, 1, 10)
SCHEDULE = "/games/2031/schedule_05_detail.html"


def day(number: int) -> date:
    return DAY + timedelta(days=number - 1)


def box(number: int) -> str:
    return f"/scores/2031/{day(number):%m%d}/kmm-ymn-{number:02}/box.html"


class World:
    """架空の取得元と、公開しない置き場。1日に1試合ずつある。"""

    def __init__(self, games: int, *extra: str) -> None:
        self.database = MemoryDatabase()
        set_enabled(self.database, Source.NPB, enabled=True)
        self.season = Season(2031, range(5, 6), games, day(2))
        numbers = range(1, games + 1)
        rows = [schedule_row(day(n), n, (1, 0)) for n in numbers]
        self.site = {box(n): home_win(day(n), n) for n in numbers}
        self.site[SCHEDULE] = schedule_html(*rows, *extra)
        self.shelf: dict[str, str] = {}
        self.asked: list[str] = []
        self.limits: list[int] = []
        self.outcome = Outcome()
        self.taken = 0
        self.mails: list[str] = []

    def open_pages(self, limit: int) -> Callable[[str], str]:
        self.limits.append(limit)
        return self.fetch

    def fetch(self, path: str) -> str:
        self.asked.append(path)
        if path not in self.site:
            message = "断られた"
            raise FetchError(message)
        return self.site[path]

    def read(self, name: str) -> str | None:
        return self.shelf.get(name)

    def write(self, name: str, text: str) -> None:
        self.shelf[name] = text

    def used_today(self, pages: int, today: date = TODAY) -> None:
        self.shelf[f"backfill/{today}.json"] = f'{{"pages": {pages}, "refused": false}}'

    def collect(self, today: date = TODAY) -> Progress:
        library = Library(self, self.open_pages, today)
        self.outcome = Outcome()
        done = collect(self.database, library, self.outcome, self.season, teams=TEAMS)
        self.taken = library.taken
        tell_new_problems(self, self.outcome, self.mails.append)
        return done


def test_集める範囲と1日の枚数は仕様のとおり() -> None:
    assert PAGES_A_DAY == 50
    assert (LAST_SEASON.year, LAST_SEASON.games) == (2026, 858)
    assert LAST_SEASON.first_part == date(2026, 7, 5)


def test_古い日から集めて公式の結果と合うかを数える() -> None:
    world = World(3)
    done = world.collect()
    assert world.asked == [SCHEDULE, box(1), box(2), box(3)]
    assert (world.taken, done) == (4, Progress(0, 0, []))
    # 終わった日は、集めた日ではなく、試合の日になる
    (first,) = finished_between(world.database, day(1), day(2))
    assert first.ended_on == day(1)


def test_1日の枚数で止まり次の日に続きから取る() -> None:
    world = World(3)
    world.used_today(48)
    done = world.collect()
    assert world.asked == [SCHEDULE, box(1)]
    assert (world.limits, world.taken, done) == ([2], 2, Progress(2, 1, []))
    # 同じ日にもう一度動かしても、1枚も増えない
    world.collect()
    assert (world.limits[-1], world.taken) == (0, 0)
    assert len(world.asked) == 2
    assert world.collect(TODAY + timedelta(days=1)).left == 0
    assert world.asked == [SCHEDULE, box(1), box(2), box(3)]


def test_日程を読む前に枚数が尽きたら残りの数だけを返して終わる() -> None:
    world = World(3)
    world.used_today(PAGES_A_DAY)
    assert world.collect() == Progress(3, None, [])
    assert world.asked == []


def test_集め終えたあとに動かしても取りに行かず記録も増えない() -> None:
    world = World(2)
    world.collect()
    count = world.database.count("SELECT COUNT(*) FROM plate_appearances")
    asked = list(world.asked)
    world.collect(TODAY + timedelta(days=1))
    assert world.outcome.saved == []
    assert world.asked == asked
    assert world.database.count("SELECT COUNT(*) FROM plate_appearances") == count


def test_断られたらその場で止まり同じ日はもう取りに行かない() -> None:
    world = World(3)
    page = world.site.pop(box(2))
    with pytest.raises(FetchError):
        world.collect()
    assert list(final_scores(world.database, 2031)) == [f"{day(1)}-kmm-ymn-01"]
    world.site[box(2)] = page
    with pytest.raises(RefusedTodayError):
        world.collect()
    assert world.asked == [SCHEDULE, box(1), box(2)]
    assert world.collect(TODAY + timedelta(days=1)).left == 0


def test_読めない言葉の試合は残さず写しから読み直せる() -> None:
    world = World(2)
    good = world.site[box(1)]
    world.site[box(1)] = good.replace("右中２①", "右中？①")
    done = world.collect()
    assert world.outcome.unknown_words == {"右中？①"}
    assert len(world.mails) == 1
    assert f"{day(1)}-kmm-ymn-01" in world.mails[0]
    assert done.left == 1
    # 次の回は写しを読むので、取得元には行かず、同じ知らせも出さない
    asked = list(world.asked)
    again = world.collect(TODAY + timedelta(days=1))
    assert (again.left, len(world.mails), world.asked) == (1, 1, asked)
    # 読めるようになれば、写しから残る
    world.shelf[f"npb.jp{box(1)}"] = good
    assert world.collect(TODAY + timedelta(days=1)).left == 0
    assert world.asked == asked


def test_途中で止まってもそれまでに残せなかった試合がoutcomeに残る() -> None:
    world = World(2)
    world.site[box(1)] = world.site[box(1)].replace("右中２①", "右中？①")
    del world.site[box(2)]
    with pytest.raises(FetchError):
        world.collect()
    assert list(world.outcome.rejected) == [f"{day(1)}-kmm-ymn-01"]


def test_残せない理由が変わったらもう一度知らせる() -> None:
    world = World(1)
    good = world.site[box(1)]
    world.site[box(1)] = good.replace("右中２①", "右中？①")
    world.collect()
    world.shelf[f"npb.jp{box(1)}"] = good.replace("右中２①", "右中２")
    world.collect()
    assert len(world.mails) == 2
    assert "打点" in world.mails[1]


@pytest.mark.parametrize(
    "row", [schedule_row(day(1), 9, cancel="見本順延"), schedule_row(day(1), 9)]
)
def test_成立したか読めない試合があれば公式戦のあとの試合で埋めずに止める(row: str) -> None:
    world = World(2, row)
    with pytest.raises(SeasonError, match="-09"):
        world.collect()
    assert world.asked == [SCHEDULE]


def test_中止の試合と公式戦のあとの試合は取らない() -> None:
    world = World(2, schedule_row(day(2), 9, cancel="中止"), schedule_row(day(3), 3, (3, 2)))
    assert world.collect().left == 0
    assert world.asked == [SCHEDULE, box(1), box(2)]


def test_日程の試合が足りなければ集め始めない() -> None:
    world = World(2)
    world.season = Season(2031, range(5, 6), 3, day(2))
    with pytest.raises(SeasonError):
        world.collect()
    assert world.asked == [SCHEDULE]


@pytest.mark.parametrize("change", ["home_runs = 2", "visitor_runs = 2", "competition = 'climax'"])
def test_残した得点と試合の種類が公式戦の結果と違えば数える(change: str) -> None:
    world = World(2)
    world.collect()
    world.database.raw.execute(f"UPDATE games SET {change} WHERE round_no = 1")  # noqa: S608 決まった文字だけ
    assert world.collect().differing == [f"{day(1)}-kmm-ymn-01"]


def test_スイッチが切れていれば写しも読まない() -> None:
    world = World(1)
    set_enabled(world.database, Source.NPB, enabled=False)
    with pytest.raises(StoppedError):
        world.collect()
    assert world.asked == []
