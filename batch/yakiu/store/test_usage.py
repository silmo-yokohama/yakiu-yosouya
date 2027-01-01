# 仕様: PRC-budget
# 設計: ARC-guards
from datetime import UTC, datetime
from typing import TYPE_CHECKING, cast

import pytest

from yakiu.domain.usage import Usage
from yakiu.store.usage import read_usage

if TYPE_CHECKING:
    from types_boto3_cloudwatch import CloudWatchClient

NOW = datetime(2031, 5, 3, 2, 0, tzinfo=UTC)


class Meter:
    """CloudWatch の返す形をまねたもの。"""

    def __init__(self, points: dict[str, list[dict[str, float]]]) -> None:
        self.points = points
        self.asked: list[dict[str, object]] = []

    def get_metric_statistics(self, **request: object) -> dict[str, object]:
        self.asked.append(request)
        return {"Datapoints": self.points[str(request["MetricName"])]}


def read(meter: object) -> Usage:
    return read_usage(cast("CloudWatchClient", meter), "abc", NOW)


def test_月の初めから今までの量を足す() -> None:
    meter = Meter(
        {
            "TotalDPU": [{"Sum": 100.5}, {"Sum": 20}],
            "ClusterStorageSize": [{"Maximum": 5}, {"Maximum": 9}],
        }
    )
    assert read(meter) == Usage(dpu=120.5, storage_bytes=9)
    dpu = next(x for x in meter.asked if x["MetricName"] == "TotalDPU")
    assert (dpu["StartTime"], dpu["EndTime"]) == (datetime(2031, 5, 1, tzinfo=UTC), NOW)
    assert dpu["Dimensions"] == [{"Name": "ClusterId", "Value": "abc"}]


def test_まだ使っていなければ0() -> None:
    assert read(Meter({"TotalDPU": [], "ClusterStorageSize": []})) == Usage(0, 0)


def test_読めなければ0と見なさずに失敗する() -> None:
    with pytest.raises(KeyError):
        read(Meter({}))
