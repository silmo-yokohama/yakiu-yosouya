# 仕様: PRC-stop
# 設計: DAT-switches, ARC-guards
import pytest

from tests.samples import MemoryDatabase
from yakiu.domain.source import Source
from yakiu.store.switches import is_enabled, set_enabled, switches_of


def test_件がなければ止まっている() -> None:
    assert not is_enabled(MemoryDatabase(), Source.NPB)


def test_取得元ごとに入れて切れる() -> None:
    database = MemoryDatabase()
    set_enabled(database, Source.NPB, enabled=True)
    assert switches_of(database) == {
        Source.NPB: True,
        Source.BASEMENT: False,
        Source.SPORTSNAVI: False,
    }
    assert is_enabled(database, Source.NPB)
    assert not is_enabled(database, Source.BASEMENT)
    set_enabled(database, Source.NPB, enabled=False)
    assert not is_enabled(database, Source.NPB)


def test_読めなければ入っていることにしない() -> None:
    database = MemoryDatabase()
    set_enabled(database, Source.NPB, enabled=True)
    database.raw.execute("DROP TABLE source_switches")
    with pytest.raises(Exception, match="no such table"):
        is_enabled(database, Source.NPB)
