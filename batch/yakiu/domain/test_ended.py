# 仕様: PRC-replay, PRC-results
# 設計: DAT-games
from datetime import datetime, timedelta, timezone

import pytest

from tests.samples import DAY
from yakiu.domain.ended import ended_on
from yakiu.domain.game import Status

TOKYO = timezone(timedelta(hours=9))


@pytest.mark.parametrize(
    ("days", "hour", "before", "expected"),
    [
        (0, 23, Status.SCHEDULED, 0),
        # 次の日の昼12時より前だけ、前の夜に終わったと見る
        (1, 11, Status.SCHEDULED, 0),
        (1, 12, Status.SCHEDULED, 1),
        (2, 11, Status.SCHEDULED, 2),
        # 続きありの印があれば、朝に取っても取り込んだ日
        (1, 11, Status.SUSPENDED, 1),
        (9, 23, Status.SUSPENDED, 9),
    ],
)
def test_終わった日を決める(days: int, hour: int, before: Status, expected: int) -> None:
    now = datetime(DAY.year, DAY.month, DAY.day, hour, tzinfo=TOKYO) + timedelta(days=days)
    assert ended_on(DAY, now, before) == DAY + timedelta(days=expected)
