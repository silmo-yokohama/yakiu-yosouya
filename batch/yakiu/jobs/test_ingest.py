# 仕様: PRC-morning, PRC-results, PRC-stop, PRC-trouble
# 設計: DAT-games, DAT-starters, DAT-moves, DAT-switches, ARC-guards
from datetime import date, datetime, timedelta, timezone

import pytest

from tests.samples import (
    DAY,
    ONE_RUN,
    QUIET,
    TEAMS,
    MemoryDatabase,
    Team,
    box_html,
    empty_row,
    home_win,
    moves_box,
    moves_html,
    schedule_html,
    schedule_row,
    starter_unit,
    starters_html,
)
from yakiu.domain.game import Status
from yakiu.domain.source import Source
from yakiu.jobs.ingest import Outcome, StoppedError, Tools, take_morning, take_results
from yakiu.sources.page import PageError
from yakiu.store.games import finished_between, games_on, unsettled
from yakiu.store.notices import moves_between, starters_on
from yakiu.store.switches import set_enabled

TOKYO = timezone(timedelta(hours=9))
NEXT = DAY + timedelta(days=1)
SCHEDULE = "/games/2031/schedule_05_detail.html"
MOVES = "/announcement/roster/roster_0502.html"
STARTERS = "/announcement/starter/"
COUNTS = (
    "SELECT COUNT(*) FROM games",
    "SELECT COUNT(*) FROM inning_runs",
    "SELECT COUNT(*) FROM batting_lines",
    "SELECT COUNT(*) FROM plate_appearances",
    "SELECT COUNT(*) FROM pitching_lines",
)


def at(day: date, hour: int = 23) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=TOKYO)


def results(tools: Tools, today: date, hour: int = 23) -> Outcome:
    outcome = Outcome()
    take_results(tools, at(today, hour), outcome)
    return outcome


def box(round_no: int = 4) -> str:
    return f"/scores/2031/0503/kmm-ymn-{round_no:02}/box.html"


class Site:
    """架空の見本を返す取得元と、公開しない置き場の代わり。"""

    def __init__(self, **pages: str) -> None:
        self.pages = dict(pages)
        self.kept: dict[str, str] = {}
        self.database = MemoryDatabase()
        set_enabled(self.database, Source.NPB, enabled=True)

    @property
    def tools(self) -> Tools:
        return Tools(self.database, self.pages.__getitem__, self.kept.__setitem__, TEAMS)

    def rows(self) -> list[int]:
        return [self.database.count(query) for query in COUNTS]


def finished() -> Site:
    site = Site()
    site.pages = {SCHEDULE: schedule_html(schedule_row(DAY, 4, (1, 0))), box(): home_win()}
    return site


def test_結果を残し2回取り込んでも増えない() -> None:
    site = finished()
    assert results(site.tools, DAY).saved == ["2031-05-03-kmm-ymn-04"]
    before = site.rows()
    assert before[0] == 1
    assert min(before) > 0
    # 取り終えた試合のページは、もう読みに行かない
    assert results(site.tools, DAY).saved == []
    assert site.rows() == before
    site.database.raw.execute("UPDATE games SET status = 'scheduled'")
    assert results(site.tools, DAY).saved == ["2031-05-03-kmm-ymn-04"]
    assert site.rows() == before
    assert set(site.kept) == {SCHEDULE, box()}


@pytest.mark.parametrize(
    ("page", "before", "after", "reason"),
    [
        (box(), "右中２①", "右中２", "打点"),
        (box(), "右中２①", "右中？①", "知らない"),
        (SCHEDULE, 'score1">1', 'score1">2', "日程のホームの得点"),
    ],
)
def test_数字の合わない試合は残さずに理由を返す(
    page: str, before: str, after: str, reason: str
) -> None:
    site = finished()
    assert before in site.pages[page]
    site.pages[page] = site.pages[page].replace(before, after)
    outcome = results(site.tools, DAY)
    assert outcome.saved == []
    assert reason in " ".join(outcome.rejected["2031-05-03-kmm-ymn-04"])
    assert site.rows() == [1, 0, 0, 0, 0]
    assert finished_between(site.database, DAY, NEXT) == ()


def test_1試合が合わなくてもほかの試合は残す() -> None:
    site = finished()
    site.pages[SCHEDULE] = schedule_html(schedule_row(DAY, 4, (1, 0)), schedule_row(DAY, 5, (1, 0)))
    site.pages[box()] = home_win().replace("右中２①", "右中２")
    site.pages[box(5)] = home_win(round_no=5)
    outcome = results(site.tools, DAY)
    assert outcome.saved == ["2031-05-03-kmm-ymn-05"]
    assert list(outcome.rejected) == ["2031-05-03-kmm-ymn-04"]


def test_ページの形が違えばその回を止める() -> None:
    site = finished()
    site.pages[box()] = home_win().replace("打点", "打点数")
    with pytest.raises(PageError):
        results(site.tools, DAY)
    assert finished_between(site.database, DAY, NEXT) == ()


@pytest.mark.parametrize(
    ("words", "row", "status"),
    [("雨天のため中止", "中止", "cancelled"), ("ノーゲーム", "ノーゲーム", "no_game")],
)
def test_成立しなかった試合はもう取りに行かない(words: str, row: str, status: str) -> None:
    site = finished()
    site.pages[SCHEDULE] = schedule_html(schedule_row(DAY, 4, cancel=row))
    site.pages[box()] = box_html(Team([QUIET]), Team([QUIET]), status=words)
    results(site.tools, DAY)
    assert unsettled(site.database, DAY) == {}
    assert site.database.raw.execute("SELECT status FROM games").fetchall() == [(status,)]
    assert finished_between(site.database, DAY, NEXT) == ()


def test_続きありの試合は終わった日の記録になる() -> None:
    site = finished()
    final = site.pages[box()]
    site.pages[box()] = box_html(Team([ONE_RUN]), Team([QUIET]), status="サスペンデッドゲーム")
    outcome = results(site.tools, DAY)
    assert outcome.waiting == {"2031-05-03-kmm-ymn-04": "続きあり"}
    assert list(unsettled(site.database, DAY).values()) == [Status.SUSPENDED]

    site.pages[box()] = final
    later = date(2031, 5, 17)
    site.pages[SCHEDULE] = schedule_html(
        schedule_row(DAY, 4, (1, 0)),
        *[empty_row(DAY + timedelta(days=n)) for n in range(1, 14)],
        schedule_row(later, 6, (0, 0)),
    )
    site.pages["/scores/2031/0517/kmm-ymn-06/box.html"] = box_html(
        Team([QUIET]), Team([QUIET]), day=later, round_no=6, status="1回裏"
    )
    outcome = results(site.tools, later)
    assert outcome.saved == ["2031-05-03-kmm-ymn-04"]
    assert list(outcome.waiting) == ["2031-05-17-kmm-ymn-06"]
    assert finished_between(site.database, DAY, later) == ()
    (game,) = finished_between(site.database, later, later + timedelta(days=1))
    assert (game.key.game_date, game.ended_on) == (DAY, later)


def test_中止のあとの振替は別の試合になる() -> None:
    site = finished()
    site.pages[SCHEDULE] = schedule_html(
        schedule_row(DAY, 4, cancel="中止"), schedule_row(NEXT, 4, (1, 0))
    )
    site.pages[box()] = box_html(Team([]), Team([]), status="中止")
    results(site.tools, DAY)
    site.pages["/scores/2031/0504/kmm-ymn-04/box.html"] = home_win(day=NEXT)
    assert results(site.tools, NEXT).saved == ["2031-05-04-kmm-ymn-04"]
    assert site.rows()[0] == 2


def morning() -> Site:
    site = Site()
    site.pages = {
        SCHEDULE: schedule_html(schedule_row(DAY, 4)),
        MOVES: moves_html(DAY - timedelta(days=1), moves_box("出場選手登録", "見本 太郎", 1)),
        STARTERS: starters_html(DAY, starter_unit("見本 太郎", "見本 次郎")),
    }
    return site


def test_朝に日程と予告先発と前の日の公示を残す() -> None:
    site = morning()
    for _ in range(2):
        take_morning(site.tools, DAY)
        assert [key.game_id for key, _ in games_on(site.database, DAY)] == ["2031-05-03-kmm-ymn-04"]
        assert [x.name for x in starters_on(site.database, DAY)] == ["見本 太郎", "見本 次郎"]
        assert len(moves_between(site.database, date(2031, 1, 1), DAY)) == 1


def test_試合のない日は予告先発を読みに行かない() -> None:
    site = morning()
    del site.pages[STARTERS]
    site.pages[SCHEDULE] = schedule_html(schedule_row(NEXT, 4))
    assert take_morning(site.tools, DAY) == ()


@pytest.mark.parametrize("take", [take_morning, results])
def test_スイッチを切ると1枚も取らない(take: object) -> None:
    site = morning()
    set_enabled(site.database, Source.NPB, enabled=False)
    assert callable(take)
    with pytest.raises(StoppedError):
        take(site.tools, DAY)
    assert site.kept == {}


def test_スイッチの行がなければ止まる() -> None:
    site = morning()
    site.database.raw.execute("DELETE FROM source_switches")
    with pytest.raises(StoppedError):
        take_morning(site.tools, DAY)


def test_途中でスイッチを切ると次の1枚から止まる() -> None:
    site = morning()

    def keep(path: str, html: str) -> None:
        site.kept[path] = html
        set_enabled(site.database, Source.NPB, enabled=False)

    tools = Tools(site.database, site.pages.__getitem__, keep, TEAMS)
    with pytest.raises(StoppedError):
        take_morning(tools, DAY)
    assert list(site.kept) == [SCHEDULE]


def test_引き分けを残す() -> None:
    site = finished()
    site.pages[SCHEDULE] = schedule_html(schedule_row(DAY, 4, (0, 0)))
    site.pages[box()] = box_html(Team([QUIET] * 12), Team([QUIET] * 12))
    assert len(results(site.tools, DAY).saved) == 1


def test_言葉を知らない続きの試合も終わった日の記録になる() -> None:
    site = finished()
    final = site.pages[box()]
    site.pages[box()] = box_html(Team([ONE_RUN]), Team([QUIET]), status="見本の言葉")
    results(site.tools, DAY)
    results(site.tools, NEXT)
    site.pages[box()] = final
    later = DAY + timedelta(days=9)
    assert results(site.tools, later).saved == ["2031-05-03-kmm-ymn-04"]
    assert finished_between(site.database, DAY, later) == ()


def test_夜遅くに終わり次の日に取った試合は始まった日の記録になる() -> None:
    site = finished()
    final = site.pages[box()]
    site.pages[box()] = box_html(Team([ONE_RUN]), Team([QUIET]), status="9回裏")
    results(site.tools, DAY)
    site.pages[box()] = final
    results(site.tools, NEXT, hour=11)
    assert len(finished_between(site.database, DAY, NEXT)) == 1


def test_次の日の昼より後に初めて取った試合は次の日の記録になる() -> None:
    # 始まった日に「続きあり」と分からなくても、次の日の朝の材料に混ぜない
    site = finished()
    after = site.pages[SCHEDULE]
    site.pages[SCHEDULE] = schedule_html(schedule_row(DAY, 4))
    results(site.tools, DAY)
    site.pages[SCHEDULE] = after
    results(site.tools, NEXT, hour=18)
    assert finished_between(site.database, DAY, NEXT) == ()
    assert len(finished_between(site.database, NEXT, NEXT + timedelta(days=1))) == 1


def test_残せない試合は14日までしか取り直さない() -> None:
    site = finished()
    site.pages[SCHEDULE] = schedule_html(
        schedule_row(DAY, 4, (1, 0)),
        *[empty_row(DAY + timedelta(days=n)) for n in range(1, 20)],
    )
    site.pages[box()] = home_win().replace("右中２①", "右中２")
    results(site.tools, DAY)
    last = results(site.tools, DAY + timedelta(days=14))
    assert (list(last.rejected), last.given_up) == (["2031-05-03-kmm-ymn-04"], [])
    site.kept.clear()
    after = results(site.tools, DAY + timedelta(days=15))
    assert (after.rejected, after.given_up) == ({}, ["2031-05-03-kmm-ymn-04"])
    assert list(site.kept) == [SCHEDULE]


def suspended(status: str) -> Site:
    """始まった日から次の年の1月まで、同じ状態のままの試合。"""
    site = finished()
    site.pages[SCHEDULE] = schedule_html(
        schedule_row(DAY, 4, (1, 0)),
        *[empty_row(DAY + timedelta(days=n)) for n in range(1, 29)],
    )
    site.pages["/games/2032/schedule_01_detail.html"] = schedule_html(
        empty_row(date(2032, 1, 5)), year=2032
    )
    site.pages[box()] = box_html(Team([ONE_RUN]), Team([QUIET]), status=status)
    results(site.tools, DAY)
    return site


def test_続きありの試合は14日を過ぎても終わった日に取る() -> None:
    site = suspended("サスペンデッドゲーム")
    later = DAY + timedelta(days=20)
    assert list(results(site.tools, later).waiting) == ["2031-05-03-kmm-ymn-04"]
    site.pages[box()] = home_win()
    assert results(site.tools, later).saved == ["2031-05-03-kmm-ymn-04"]
    assert finished_between(site.database, DAY, later) == ()


def test_続きありのまま年が変わった試合は取るのをやめる() -> None:
    site = suspended("サスペンデッドゲーム")
    site.kept.clear()
    assert results(site.tools, date(2032, 1, 20)).given_up == ["2031-05-03-kmm-ymn-04"]
    assert box() not in site.kept


def test_知らない状態のままの試合は14日までしか取り直さない() -> None:
    site = suspended("見本の言葉")
    last = results(site.tools, DAY + timedelta(days=14))
    assert list(last.waiting) == ["2031-05-03-kmm-ymn-04"]
    site.kept.clear()
    assert results(site.tools, DAY + timedelta(days=15)).given_up == ["2031-05-03-kmm-ymn-04"]
    assert list(site.kept) == [SCHEDULE]


def test_新しい日の試合から先に取る() -> None:
    site = finished()
    site.pages[box()] = home_win().replace("右中２①", "右中２")
    site.pages[SCHEDULE] = schedule_html(
        schedule_row(DAY, 4, (1, 0)), schedule_row(NEXT, 5, (1, 0))
    )
    results(site.tools, DAY)
    site.pages["/scores/2031/0504/kmm-ymn-05/box.html"] = home_win(NEXT, 5)
    site.kept.clear()
    results(site.tools, NEXT)
    assert list(site.kept) == [SCHEDULE, "/scores/2031/0504/kmm-ymn-05/box.html", box()]


def test_日程から消えた試合は理由を返す() -> None:
    site = finished()
    site.pages[SCHEDULE] = schedule_html(schedule_row(DAY, 4))
    results(site.tools, DAY)
    site.pages[SCHEDULE] = schedule_html(schedule_row(DAY, 5))
    assert results(site.tools, DAY).rejected == {"2031-05-03-kmm-ymn-04": ("日程から試合が消えた",)}


def test_日程の状態を知らない試合があっても次の日の試合を取る() -> None:
    site = finished()
    site.pages[SCHEDULE] = schedule_html(
        schedule_row(DAY, 4, cancel="見本順延"), schedule_row(NEXT, 5, (1, 0))
    )
    site.pages[box()] = box_html(Team([]), Team([]), status="中止")
    site.pages["/scores/2031/0504/kmm-ymn-05/box.html"] = home_win(NEXT, 5)
    results(site.tools, DAY)
    outcome = results(site.tools, NEXT)
    assert outcome.saved == ["2031-05-04-kmm-ymn-05"]
    assert list(outcome.rejected) == ["2031-05-03-kmm-ymn-04"]


def test_止まっていた間の試合をあとから拾う() -> None:
    site = finished()
    results(site.tools, DAY)
    third = DAY + timedelta(days=2)
    site.pages[SCHEDULE] = schedule_html(
        schedule_row(DAY, 4, (1, 0)), schedule_row(NEXT, 5, (1, 0)), schedule_row(third, 6)
    )
    site.pages["/scores/2031/0504/kmm-ymn-05/box.html"] = home_win(NEXT, 5)
    outcome = results(site.tools, third)
    assert outcome.saved == ["2031-05-04-kmm-ymn-05"]
    # 始まっていない試合のページは読みに行かない
    assert outcome.waiting == {"2031-05-05-kmm-ymn-06": "まだ始まっていない"}


def test_途中で止まってもそこまでに残した試合が分かる() -> None:
    site = finished()
    site.pages[SCHEDULE] = schedule_html(schedule_row(DAY, 4, (1, 0)), schedule_row(DAY, 5, (1, 0)))
    site.pages[box(5)] = home_win(round_no=5).replace("打点", "打点数")
    outcome = Outcome()
    with pytest.raises(PageError):
        take_results(site.tools, at(DAY), outcome)
    assert outcome.saved == ["2031-05-03-kmm-ymn-04"]


def test_全部の試合が中止なら予告先発を読みに行かない() -> None:
    site = morning()
    del site.pages[STARTERS]
    site.pages[SCHEDULE] = schedule_html(schedule_row(DAY, 4, cancel="中止"))
    assert len(take_morning(site.tools, DAY)) == 1
