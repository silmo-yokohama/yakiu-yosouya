# 仕様: PRC-materials, PRC-notes, PRC-replay
# 設計: DAT-starters, DAT-moves, DAT-absences
from dataclasses import replace
from datetime import timedelta

from tests.samples import DAY, MemoryDatabase
from yakiu.domain.game import GameKey, MoveKind, RosterMove, ScheduledGame, Side, Starter, Status
from yakiu.domain.notes import Absence, Link
from yakiu.store.games import save_schedule
from yakiu.store.notes import save_absence
from yakiu.store.notices import moves_between, save_moves, save_starters, starters_on

KEY = GameKey(DAY, "kmm", "ymn", 4)
NEXT = DAY + timedelta(days=1)


def test_予告先発は取り直すと新しい方になる() -> None:
    database = MemoryDatabase()
    save_schedule(database, [ScheduledGame(KEY, "見本", "14:00", Status.SCHEDULED)])
    first = Starter(KEY.game_id, Side.HOME, "見本 太郎")
    save_starters(database, [first])
    changed = replace(first, name="見本 次郎", player_id="2")
    save_starters(database, [changed])
    assert starters_on(database, DAY) == (changed,)
    assert starters_on(database, NEXT) == ()


def test_公示は2回入れても増えず最後の日を含まない() -> None:
    database = MemoryDatabase()
    move = RosterMove(DAY, "kmm", MoveKind.REMOVED, "1", "見本 太郎", "投手")
    save_moves(database, [move])
    save_moves(database, [move])
    assert moves_between(database, DAY, NEXT) == (move,)
    assert moves_between(database, DAY - timedelta(days=1), DAY) == ()


def test_抜けた理由はその朝までに分かった分だけを同じ日の抹消に付ける() -> None:
    database = MemoryDatabase()
    kinds = (MoveKind.REGISTERED, MoveKind.REMOVED)
    save_moves(database, [RosterMove(DAY, "kmm", x, "1", "見本 太郎", "投手") for x in kinds])
    later = RosterMove(NEXT, "kmm", MoveKind.REMOVED, "1", "見本 太郎", "投手")
    save_moves(
        database, [later, RosterMove(DAY, "kmm", MoveKind.REMOVED, "2", "見本 次郎", "捕手")]
    )
    link = Link("見本スポーツ", "https://example.com/1", "example.com")
    save_absence(database, Absence("1", "右ひじの張り", (link,)), DAY, NEXT + timedelta(days=1))
    # 次の日の朝には、まだ分かっていない
    assert {x.reason for x in moves_between(database, DAY, NEXT)} == {""}
    # 分かった朝も、そのあとの朝も、同じ理由を使う
    for days in (1, 3):
        found = moves_between(database, DAY, NEXT + timedelta(days=days))
        assert {(x.move_date, x.kind, x.player_id): x.reason for x in found} == {
            (DAY, MoveKind.REGISTERED, "1"): "",
            (DAY, MoveKind.REMOVED, "1"): "右ひじの張り",
            (DAY, MoveKind.REMOVED, "2"): "",
            (NEXT, MoveKind.REMOVED, "1"): "",
        }
        assert all(x.links == ((link,) if x.reason else ()) for x in found)
