# 仕様: PRC-budget
# 設計: ARC-guards
import pytest

from yakiu.domain.spend import (
    DOLLAR,
    LIGHT_MODEL,
    LIMITS,
    MAIN_MODEL,
    PRICES,
    Level,
    Spent,
    Tokens,
    cost_of,
    level_of,
)
from yakiu.domain.usage import Place


@pytest.mark.parametrize(
    ("total", "first_half", "level"),
    [
        (49, 49, Level.NORMAL),
        (50, 50, Level.CAREFUL),
        # 半分の日のあとに50ドルへ届いたときは、ふつうの勢い
        (60, 49, Level.NORMAL),
        (79, 50, Level.CAREFUL),
        (80, 0, Level.LIGHT),
        (89, 60, Level.LIGHT),
        (90, 0, Level.STOPPED),
    ],
)
def test_本番は50と80と90ドルで書き方を変える(total: int, first_half: int, level: Level) -> None:
    spent = Spent(total * DOLLAR, first_half * DOLLAR)
    assert level_of(spent, LIMITS[Place.PRODUCTION]) is level


def test_線の1つ手前では変えない() -> None:
    limits = LIMITS[Place.PRODUCTION]
    assert level_of(Spent(90 * DOLLAR - 1), limits) is Level.LIGHT
    assert level_of(Spent(80 * DOLLAR - 1), limits) is Level.NORMAL


def test_検証環境は10ドルで止めるだけ() -> None:
    limits = LIMITS[Place.STAGING]
    assert level_of(Spent(10 * DOLLAR - 1, 10 * DOLLAR - 1), limits) is Level.NORMAL
    assert level_of(Spent(10 * DOLLAR), limits) is Level.STOPPED


def test_額は種類ごとの値段で出し端数は切り上げる() -> None:
    million = 1_000_000
    # 4 + 5 + 0.2 + 20 ドル
    assert cost_of(MAIN_MODEL, Tokens(million, million, million, million)) == 29_200_000
    assert cost_of(MAIN_MODEL, Tokens(0, 0, 1, 0)) == 1


def test_使うモデルの値段がある() -> None:
    assert {MAIN_MODEL, LIGHT_MODEL} <= set(PRICES)
