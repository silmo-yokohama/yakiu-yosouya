# 仕様: PRC-budget
# 設計: ARC-guards
from typing import TYPE_CHECKING, cast

from yakiu.domain.usage import Place
from yakiu.store.clusters import read_clusters

if TYPE_CHECKING:
    from types_boto3_ssm import SSMClient


class Parameters:
    """here の側の名前の下に書いてあるものだけを返す。"""

    def __init__(self, here: str, **values: str) -> None:
        self.known = {f"/yakiu/{here}/cluster-id/{place}": x for place, x in values.items()}

    def get_parameters(self, Names: list[str]) -> dict[str, object]:  # noqa: N803 AWS の名前
        found = [{"Name": n, "Value": self.known[n]} for n in Names if n in self.known]
        return {"Parameters": found}


def test_作ってある側だけを返す() -> None:
    both = cast("SSMClient", Parameters("stg", stg="a", prod="b"))
    assert read_clusters(both, "/yakiu/stg/cluster-id/") == {
        Place.STAGING: "a",
        Place.PRODUCTION: "b",
    }
    first = cast("SSMClient", Parameters("stg", stg="a"))
    assert read_clusters(first, "/yakiu/stg/cluster-id/") == {Place.STAGING: "a"}


def test_相手の側の名前の下は読まない() -> None:
    both = cast("SSMClient", Parameters("stg", stg="a", prod="b"))
    assert read_clusters(both, "/yakiu/prod/cluster-id/") == {}
