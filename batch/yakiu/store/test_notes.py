# 仕様: PRC-notes
# 設計: DAT-absences, DAT-stories, DAT-kpts
import json
from datetime import timedelta

from tests.samples import DAY, MemoryDatabase
from yakiu.domain.game import MoveKind, RosterMove
from yakiu.domain.notes import Absence, Kpt, Link, Story, Try, TryState
from yakiu.domain.scoring import Mark
from yakiu.store.notes import (
    save_absence,
    save_kpt,
    save_stories,
    stories_of,
    unexplained,
    without_kpt,
)
from yakiu.store.notices import save_moves
from yakiu.store.test_writings import NOW
from yakiu.store.writings import Review, save_review

NEXT = DAY + timedelta(days=1)
THIRD = DAY + timedelta(days=2)
REASON = Absence("1", "右ひじの張り", (Link("架空新聞", "https://example.com/a", "example.com"),))
KPT = Kpt("g1", ("先発の読み",), (), (Try("救援を重く見る", TryState.NEXT),))

STORY = Story("g1", "古巣との対決", REASON.links)


def _move(day: int, player_id: str, kind: MoveKind = MoveKind.REMOVED) -> RosterMove:
    return RosterMove(DAY + timedelta(days=day), "db", kind, player_id, "見本 太郎", "投手")


def test_抜けたままで理由の分からない選手を新しい順に返す() -> None:
    database = MemoryDatabase()
    back = [_move(0, "3"), _move(1, "3", MoveKind.REGISTERED)]
    save_moves(database, [_move(0, "1"), _move(1, "2"), *back])
    assert [x.player_id for x in unexplained(database, DAY, THIRD)] == ["2", "1"]
    assert [x.player_id for x in unexplained(database, NEXT, THIRD)] == ["2"]
    # まだ戻っていない日に見れば、戻った選手も入る
    assert {x.player_id for x in unexplained(database, DAY, NEXT)} == {"1", "3"}


def test_分かった理由はもう調べず次に抜けたら調べ直す() -> None:
    database = MemoryDatabase()
    save_moves(database, [_move(0, "1")])
    save_absence(database, REASON, DAY, NEXT)
    assert unexplained(database, DAY, THIRD) == ()
    again = [_move(1, "1", MoveKind.REGISTERED), _move(2, "1")]
    save_moves(database, again)
    assert unexplained(database, DAY, THIRD + timedelta(days=1)) == (again[1],)


def test_昨季の朝にあとから分かった理由があってももう調べない() -> None:
    database = MemoryDatabase()
    save_moves(database, [_move(0, "1")])
    save_absence(database, REASON, DAY, THIRD + timedelta(days=200))
    assert unexplained(database, DAY, THIRD) == ()


def test_一度残した理由は書き換えない() -> None:
    database = MemoryDatabase()
    save_absence(database, REASON, DAY, NEXT)
    save_absence(database, Absence("1", "別の理由", ()), DAY, THIRD)
    rows = database.raw.execute("SELECT fact, links FROM absence_reasons").fetchall()
    ((fact, links),) = rows
    assert fact == "右ひじの張り"
    link = {"name": "架空新聞", "url": "https://example.com/a", "site": "example.com"}
    assert json.loads(links) == [link]


def test_反省のない試合だけを返し書き直すと新しくなる() -> None:
    database = MemoryDatabase()
    for game_id in ("g1", "g2"):
        save_review(database, Review(game_id, DAY, Mark.MISS, None), NOW)
    assert without_kpt(database) == {"g1": DAY, "g2": DAY}
    save_kpt(database, KPT, DAY, NEXT)
    save_kpt(database, Kpt("g1", (), ("打線の読み",), ()), DAY, THIRD)
    assert without_kpt(database) == {"g2": DAY}
    (body,) = database.raw.execute("SELECT body FROM kpts").fetchone()
    assert json.loads(body) == {"keep": [], "problem": ["打線の読み"], "tries": []}


def test_試合の因縁を出典ごと残し書き直すと新しくなる() -> None:
    database = MemoryDatabase()
    new = Story("g1", "首位打者どうし", REASON.links)
    save_stories(database, "g1", [STORY], DAY)
    save_stories(database, "g1", [new], NEXT)
    assert stories_of(database, "g1", NEXT) == (new,)
    assert stories_of(database, "g2", NEXT) == ()
    # あとから調べた分を、前の日の予想に混ぜない
    assert stories_of(database, "g1", DAY) == ()
