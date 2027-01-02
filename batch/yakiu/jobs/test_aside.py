# 仕様: PRC-backfill, PRC-trouble
# 設計: ARC-services
import pytest

from yakiu.jobs.aside import take_aside
from yakiu.jobs.backfill import SeasonError
from yakiu.sources.fetch import FetchError
from yakiu.sources.page import PageError


def _failing(error: Exception) -> int:
    raise error


@pytest.mark.parametrize("left", [0, 2])
def test_残りの年の数をそのまま返し知らせない(left: int) -> None:
    told: list[str] = []
    assert take_aside(lambda: left, told.append) == left
    assert told == []


@pytest.mark.parametrize("error", [PageError("見出しが違う"), SeasonError("858に足りない")])
def test_形が違って読めなければ一度だけ知らせて空を返す(error: Exception) -> None:
    told: list[str] = []
    assert take_aside(lambda: _failing(error), told.append) is None
    assert told == [str(error)]


def test_取得を断られたときは受け止めずに上げる() -> None:
    told: list[str] = []
    with pytest.raises(FetchError):
        take_aside(lambda: _failing(FetchError("断られた")), told.append)
    assert told == []
