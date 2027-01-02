# 設計: ARC-services
from datetime import date

import pytest

from yakiu.store.database import day_of


def test_日付はそのまま返す() -> None:
    assert day_of(date(2031, 5, 4)) == date(2031, 5, 4)


@pytest.mark.parametrize("value", ["2031-05-04", None, 20310504])
def test_日付でない値は直さずに止める(value: object) -> None:
    with pytest.raises(TypeError, match="日付ではない"):
        day_of(value)
