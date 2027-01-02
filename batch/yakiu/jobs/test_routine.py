# 仕様: PRC-notes, PRC-results, PRC-stop
# 設計: ARC-notes
import json
from datetime import timedelta

from tests.samples import DAY, MemoryDatabase
from yakiu.domain.game import GameKey, MoveKind, RosterMove, ScheduledGame, Status
from yakiu.domain.notes import Kpt
from yakiu.domain.scoring import Mark
from yakiu.domain.source import Source
from yakiu.jobs.routine import request_text
from yakiu.store.notes import save_kpt
from yakiu.store.notices import save_moves
from yakiu.store.test_writings import NOW
from yakiu.store.writings import Review, save_review

MORNING = DAY + timedelta(days=7)
ALL = dict.fromkeys(Source, True)
SCHEDULE = [
    ScheduledGame(GameKey(x, "db", "c", 5), "見本", "18:00", Status.SCHEDULED)
    for x in (DAY, MORNING)
]


def test_反省のない試合と1週間に抜けた選手とその朝の試合だけを頼む() -> None:
    database = MemoryDatabase()
    for game_id in ("g1", "g2"):
        save_review(database, Review(game_id, DAY, Mark.MISS, None), NOW)
    save_kpt(database, Kpt("g1", (), (), ()), DAY, MORNING)
    moves = [
        RosterMove(DAY + timedelta(days=x), "db", MoveKind.REMOVED, str(x), "見本 太郎", "投手")
        for x in (-1, 0, 7)
    ]
    save_moves(database, moves)
    games = [{"id": x, "home": "db"} for x in ("g1", "g2", "g3")]
    assert json.loads(request_text(database, MORNING, games, SCHEDULE, ALL)) == {
        "date": "2031-05-10",
        "players": [
            {
                "playerId": "0",
                "name": "見本 太郎",
                "team": "DeNA",
                "position": "投手",
                "removedOn": "2031-05-03",
            }
        ],
        "playing": [
            {"gameId": "2031-05-10-db-c-05", "home": "DeNA", "visitor": "広島", "park": "見本"}
        ],
        "games": [{"id": "g2", "home": "db"}],
    }


def test_止めた取得元の数字が入った試合は頼まない() -> None:
    database = MemoryDatabase()
    for game_id in ("g1", "g2"):
        save_review(database, Review(game_id, DAY, Mark.MISS, None), NOW)
    games = [
        {"id": "g1", "prediction": {"materials": [{"sources": ["npb"]}]}},
        {"id": "g2", "prediction": {"materials": [{"sources": ["npb", "basement"]}]}},
    ]
    asked = {}
    for basement in (False, True):
        text = request_text(database, MORNING, games, SCHEDULE, ALL | {Source.BASEMENT: basement})
        asked[basement] = [x["id"] for x in json.loads(text)["games"]]
    assert asked == {False: ["g1"], True: ["g1", "g2"]}


def test_NPB公式を止めたら印のない結果も選手も頼まない() -> None:
    database = MemoryDatabase()
    save_review(database, Review("g1", DAY, Mark.MISS, None), NOW)
    save_moves(database, [RosterMove(DAY, "db", MoveKind.REMOVED, "1", "見本 太郎", "投手")])
    games = [{"id": "g1", "starters": {"home": "見本 次郎"}, "result": {"score": {}}}]
    text = request_text(database, MORNING, games, SCHEDULE, ALL | {Source.NPB: False})
    assert json.loads(text) == {"date": "2031-05-10", "players": [], "playing": [], "games": []}
