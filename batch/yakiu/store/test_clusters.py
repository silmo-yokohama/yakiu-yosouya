# 仕様: PRC-budget
# 設計: ARC-guards
from typing import TYPE_CHECKING, cast

from yakiu.domain.usage import Place
from yakiu.store.clusters import read_clusters

if TYPE_CHECKING:
    from types_boto3_ssm import SSMClient


class Parameters:
    def __init__(self, **values: str) -> None:
        self.values = values

    def get_parameters(self, Names: list[str]) -> dict[str, object]:  # noqa: N803 AWS の名前
        known = {f"/yakiu/{place}/cluster-id": value for place, value in self.values.items()}
        return {"Parameters": [{"Name": n, "Value": known[n]} for n in Names if n in known]}


def test_作ってある側だけを返す() -> None:
    both = Parameters(stg="a", prod="b")
    assert read_clusters(cast("SSMClient", both)) == {Place.STAGING: "a", Place.PRODUCTION: "b"}
    assert read_clusters(cast("SSMClient", Parameters(stg="a"))) == {Place.STAGING: "a"}
