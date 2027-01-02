# 仕様: PRC-replay
# 設計: DAT-games, DAT-starters, DAT-moves, DAT-stories
from dataclasses import replace
from datetime import date, timedelta

from tests.samples import DAY, TEAMS, MemoryDatabase, home_win
from yakiu.domain.awards import Award
from yakiu.domain.careers import Career, ClubYear
from yakiu.domain.duels import Ledger, PitcherYear
from yakiu.domain.game import GameRecord, MoveKind, Outing, RosterMove, Side, Starter
from yakiu.domain.notes import Story
from yakiu.jobs.replay import replay
from yakiu.sources.npb_box import read_box
from yakiu.store.awards import save_awards
from yakiu.store.careers import save_career
from yakiu.store.duels import save_season
from yakiu.store.games import save_game
from yakiu.store.notes import save_stories
from yakiu.store.notices import save_moves, save_starters

SINCE = date(2031, 1, 1)


def game(offset: int, ended_on: date | None = None) -> GameRecord:
    day = DAY + timedelta(days=offset)
    html = home_win(day=day, round_no=offset + 5)
    return read_box(html, ended_on=ended_on or day, teams=TEAMS)


def move(offset: int) -> RosterMove:
    day = DAY + timedelta(days=offset)
    return RosterMove(day, "kmm", MoveKind.REGISTERED, "1", "見本 太郎", "投手")


def filled() -> tuple[MemoryDatabase, list[GameRecord]]:
    database = MemoryDatabase()
    games = [game(offset) for offset in (-1, 0, 1)]
    for one in games:
        save_game(database, one)
    save_moves(database, [move(-1), move(0), move(1)])
    return database, games


def test_その日より後の記録を使わない() -> None:
    database, (before, today, _) = filled()
    found = replay(database, DAY, since=SINCE)
    # 書いた記録が、そのままの形で戻ってくる
    assert found.morning.past == (before,)
    assert found.morning.moves == (move(-1),)
    assert [plan.key for plan in found.morning.plans] == [today.key]
    assert found.results == (today,)
    assert found.problems == {}


def test_前の年までの試合の結果と表彰と登板と経歴を朝の材料に入れる() -> None:
    database, _ = filled()
    ledger = Ledger((), (PitcherYear(DAY.year - 1, "kmm", "見本 太郎", sure=True),))
    award = Award(DAY.year - 1, "1", "見本賞")
    save_season(database, ledger)
    save_awards(database, [award])
    career = Career("1", "", (ClubYear(DAY.year - 1, "読売"),), DAY)
    save_career(database, career)
    old = game(0)
    key = replace(old.key, game_date=DAY.replace(year=DAY.year - 1))
    save_game(database, replace(old, key=key, ended_on=key.game_date))
    found = replay(database, DAY, since=SINCE).morning.earlier
    rivals = {Side.HOME: key.visitor, Side.VISITOR: key.home}
    assert (found.ledger, found.awards) == (ledger, (award,))
    assert found.careers == {"1": career}
    assert found.outings
    assert set(found.outings) == {
        Outing(key.game_date.year, rivals[x.side], x) for x in old.pitching
    }


def test_後の記録があってもなくても朝の材料は同じ() -> None:
    full, (before, today, _) = filled()
    early = MemoryDatabase()
    for one in (before, today):
        save_game(early, one)
    save_moves(early, [move(-1)])
    assert replay(full, DAY, since=SINCE) == replay(early, DAY, since=SINCE)


def test_後の日に終わった続きの試合はまだ使わない() -> None:
    database, (before, *_) = filled()
    save_game(database, game(-2, ended_on=DAY + timedelta(days=5)))
    assert replay(database, DAY, since=SINCE).morning.past == (before,)


def test_予告先発の記録がなければ実際の先発を使う() -> None:
    database, (_, today, _) = filled()
    (plan,) = replay(database, DAY, since=SINCE).morning.plans
    assert [(x.side, x.player_id) for x in plan.starters] == [
        (Side.VISITOR, "300"),
        (Side.HOME, "400"),
    ]
    notice = Starter(today.key.game_id, Side.HOME, "見本 予告")
    save_starters(database, [notice])
    (plan,) = replay(database, DAY, since=SINCE).morning.plans
    assert plan.starters == (notice,)


def test_検算の合わない試合は理由が出る() -> None:
    database, _ = filled()
    database.raw.execute("UPDATE games SET home_runs = 9 WHERE game_date = ?", (DAY.isoformat(),))
    found = replay(database, DAY, since=SINCE)
    assert list(found.problems) == [f"{DAY.isoformat()}-kmm-ymn-05"]


def test_その朝までに調べた因縁だけを入れる() -> None:
    database, (before, today, _) = filled()
    story = Story(today.key.game_id, "古巣との対決", ())
    for one in (before, today):
        game_id = one.key.game_id
        save_stories(database, game_id, [Story(game_id, story.fact, ())], DAY)
    assert replay(database, DAY, since=SINCE).morning.stories == (story,)
    save_stories(database, today.key.game_id, [story], DAY + timedelta(days=1))
    assert replay(database, DAY, since=SINCE).morning.stories == ()
