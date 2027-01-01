# 仕様: PRC-budget
# 設計: ARC-guards
"""本番と検証環境のデータベースの名前。組み立てたときに、AWS のパラメータに書いてある。"""

from collections.abc import Mapping
from typing import TYPE_CHECKING

from yakiu.domain.usage import Place

if TYPE_CHECKING:
    from types_boto3_ssm import SSMClient


def parameter_of(place: Place) -> str:
    return f"/yakiu/{place}/cluster-id"


def read_clusters(ssm: "SSMClient") -> Mapping[Place, str]:
    """まだ作っていない側は入らない。読む権限がないときなど、ほかの失敗は例外のまま上げる。"""
    answer = ssm.get_parameters(Names=[parameter_of(place) for place in Place])
    found = {item["Name"]: item["Value"] for item in answer["Parameters"]}
    return {place: found[parameter_of(place)] for place in Place if parameter_of(place) in found}
