# 仕様: PRC-pitches, PRC-stop
# 設計: DAT-pages
from datetime import timedelta

from tests.samples import DAY, MemoryDatabase
from yakiu.domain.source import Source
from yakiu.store.pages import (
    Page,
    State,
    forget_found,
    is_refused,
    lift_refusal,
    page_of,
    save_page,
    states_on,
)

ONE = Source.SPORTSNAVI
NEXT = DAY + timedelta(days=1)


def test_読む前に残した分も1枚と数える() -> None:
    database = MemoryDatabase()
    save_page(database, ONE, "/a", DAY, Page(State.READING, ""))
    save_page(database, ONE, "/a", DAY, Page(State.READ, "架空の見本"))
    save_page(database, ONE, "/b", DAY, Page(State.READING, ""))
    save_page(database, Source.BASEMENT, "/c", DAY, Page(State.READ, ""))
    assert sorted(states_on(database, ONE, DAY)) == [State.READ, State.READING]
    assert states_on(database, ONE, NEXT) == ()


def test_いちばん新しい結果を返す() -> None:
    database = MemoryDatabase()
    assert page_of(database, ONE, "/a") is None
    save_page(database, ONE, "/a", DAY, Page(State.READ, "1"))
    assert page_of(database, ONE, "/a", since=NEXT) is None
    save_page(database, ONE, "/a", NEXT, Page(State.READ, "2"))
    assert page_of(database, ONE, "/a") == Page(State.READ, "2")


def test_断られた印は外すまで残る() -> None:
    database = MemoryDatabase()
    save_page(database, ONE, "/a", DAY, Page(State.REFUSED, ""))
    assert is_refused(database, ONE)
    assert not is_refused(database, Source.BASEMENT)
    lift_refusal(database, ONE)
    assert not is_refused(database, ONE)
    # 断られた日のうちは、まだ読まない
    assert states_on(database, ONE, DAY) == (State.FAILED,)


def test_中身を消しても読んだことは残る() -> None:
    database = MemoryDatabase()
    for source in (ONE, Source.BASEMENT):
        save_page(database, source, "/a", DAY, Page(State.READ, "1"))
    forget_found(database, ONE)
    assert page_of(database, ONE, "/a") == Page(State.READ, "")
    assert page_of(database, Source.BASEMENT, "/a") == Page(State.READ, "1")
