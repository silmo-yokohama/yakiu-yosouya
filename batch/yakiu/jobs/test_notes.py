# 仕様: PRC-notes, PRC-morning, PRC-replay
# 設計: ARC-notes
# 架空の見本。選手、番号、報道は、どれも作り物
import json
from datetime import timedelta

from tests.samples import DAY, MemoryDatabase
from yakiu.domain.game import MoveKind, RosterMove
from yakiu.domain.scoring import Mark
from yakiu.jobs.notes import receive_notes, receive_stories
from yakiu.sources.fetch import Opener, Reply
from yakiu.store.notes import stories_of, without_kpt
from yakiu.store.notices import moves_between, save_moves
from yakiu.store.test_writings import NOW
from yakiu.store.writings import Review, save_review

MORNING = DAY + timedelta(days=1)
LINKS = [
    {"name": "架空新聞", "url": "https://news.example.com/a"},
    {"name": "見本スポーツ", "url": "https://www.example.org/b"},
]


def _database() -> MemoryDatabase:
    database = MemoryDatabase()
    save_moves(database, [RosterMove(DAY, "db", MoveKind.REMOVED, "1", "見本 太郎", "投手")])
    save_review(database, Review("g1", DAY, Mark.MISS, None), NOW)
    return database


def _reply(day: str, told: str = "g3") -> Opener:
    absences = [{"playerId": x, "fact": "右ひじの張り", "links": LINKS} for x in ("1", "2")]
    stories = [
        {"gameId": x, "fact": "先発は去年まで相手の選手", "links": LINKS} for x in (told, "g9")
    ]
    kpt = [{"gameId": x, "keep": ["先発の読み"], "problem": [], "try": []} for x in ("g1", "g9")]
    body = json.dumps({"date": day, "absences": absences, "stories": stories, "kpt": kpt}).encode()
    return lambda _host, _path: Reply(200, body)


def test_頼んだ選手の理由とその日の試合の因縁と反省だけを残す() -> None:
    database = _database()
    notes = receive_notes(database, MORNING, {"g3"}, _reply(MORNING.isoformat()))
    assert notes is not None
    assert notes.dropped == 3
    (move,) = moves_between(database, DAY, MORNING)
    assert move.reason == "右ひじの張り"
    assert without_kpt(database) == {}
    assert [x.fact for x in stories_of(database, "g3", MORNING)] == ["先発は去年まで相手の選手"]
    rows = database.raw.execute("SELECT game_id, game_date, written_on FROM kpts").fetchall()
    assert rows == [("g1", DAY, MORNING)]
    # 受け取った分は、もう待っていない
    again = receive_notes(database, MORNING, {"g3"}, _reply(MORNING.isoformat()))
    assert again is not None
    assert (again.absences, again.kpts, again.dropped) == ((), (), 5)
    assert again.stories == notes.stories


def test_書き直したファイルから消えた因縁は残さない() -> None:
    database = _database()
    for told in ("g3", "g4"):
        receive_notes(database, MORNING, {"g3", "g4"}, _reply(MORNING.isoformat(), told))
    assert stories_of(database, "g3", MORNING) == ()
    assert len(stories_of(database, "g4", MORNING)) == 1


def test_再生では因縁だけを受け取る() -> None:
    database = _database()
    receive_stories(database, MORNING, {"g3"}, _reply(MORNING.isoformat()))
    assert stories_of(database, "g3", MORNING)
    (move,) = moves_between(database, DAY, MORNING)
    assert not move.reason
    assert without_kpt(database) == {"g1": DAY}


def test_再生で別の日のファイルや置かれていない朝は因縁を残さない() -> None:
    database = _database()
    receive_stories(database, MORNING, {"g3"}, _reply(DAY.isoformat()))
    receive_stories(database, MORNING, {"g3"}, lambda _host, _path: Reply(404, b""))
    receive_stories(database, MORNING, {"g3"}, lambda _host, _path: Reply(200, b"{"))
    assert stories_of(database, "g3", MORNING) == ()


def test_別の日のファイルや置かれていない朝は何も残さず続ける() -> None:
    database = _database()
    assert receive_notes(database, MORNING, {"g3"}, _reply(DAY.isoformat())) is None
    assert receive_notes(database, MORNING, {"g3"}, lambda _host, _path: Reply(404, b"")) is None
    (move,) = moves_between(database, DAY, MORNING)
    assert move.reason == ""
    assert without_kpt(database) == {"g1": DAY}
