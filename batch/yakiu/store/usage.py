# 仕様: PRC-budget
# 設計: ARC-guards
"""データベースが数えている、使った量を読む。"""

from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from yakiu.domain.usage import Usage

if TYPE_CHECKING:
    from types_boto3_cloudwatch import CloudWatchClient

NAMESPACE = "AWS/AuroraDSQL"
_DAY = 86_400


def read_usage(cloudwatch: "CloudWatchClient", cluster_id: str, now: datetime) -> Usage:
    """その月の初めから今までの量。now は UTC で渡す。請求の月が UTC で区切られるため。

    読めないときは例外のまま上げる。量が分からないまま動かさないため。
    数字が1つもないときは、まだ使っていないと見る。
    """
    month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    dimensions = [{"Name": "ClusterId", "Value": cluster_id}]
    dpu = cloudwatch.get_metric_statistics(
        Namespace=NAMESPACE,
        MetricName="TotalDPU",
        Dimensions=dimensions,  # type: ignore[arg-type]  # 辞書の形は同じ
        StartTime=month,
        EndTime=now,
        Period=_DAY,
        Statistics=["Sum"],
    )
    storage = cloudwatch.get_metric_statistics(
        Namespace=NAMESPACE,
        MetricName="ClusterStorageSize",
        Dimensions=dimensions,  # type: ignore[arg-type]  # 辞書の形は同じ
        StartTime=now - timedelta(days=2),
        EndTime=now,
        Period=_DAY,
        Statistics=["Maximum"],
    )
    return Usage(
        dpu=sum(point["Sum"] for point in dpu["Datapoints"]),
        storage_bytes=max((point["Maximum"] for point in storage["Datapoints"]), default=0),
    )
