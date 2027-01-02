# 仕様: PRC-backfill, PRC-trouble
# 設計: ARC-services
import pytest

from yakiu.jobs.aside import collect_years, take_aside
from yakiu.jobs.backfill import SeasonError
from yakiu.sources.fetch import FetchError, PageLimitError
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


@pytest.mark.parametrize(("limit", "left"), [(0, 3), (2, 1), (3, 0)])
def test_今日の枚数に届くまで1年ずつ残し残りの数を返す(limit: int, left: int) -> None:
    saved: list[int] = []

    def read(year: int) -> int:
        if len(saved) == limit:
            raise PageLimitError
        return year

    years = [2031, 2030, 2029]
    assert collect_years(years, read, saved.append) == left
    assert saved == years[:limit]
