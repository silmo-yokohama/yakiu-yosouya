# 仕様: PRC-budget
# 設計: ARC-guards
"""本番と検証環境のデータベースの名前。組み立てたときに、AWS のパラメータに書いてある。"""

from collections.abc import Mapping
from typing import TYPE_CHECKING

from yakiu.domain.usage import Place

if TYPE_CHECKING:
    from types_boto3_ssm import SSMClient


def read_clusters(ssm: "SSMClient", folder: str) -> Mapping[Place, str]:
    """folder は、名前を置く所の頭。Terraform が環境変数で渡す（infra/database.tf）。

    自分の側に、両方の環境の分が書いてある。プログラムの役割が、相手の側を読めないため。
    まだ作っていない側は入らない。読む権限がないときなど、ほかの失敗は例外のまま上げる。
    """
    names = {place: f"{folder}{place}" for place in Place}
    answer = ssm.get_parameters(Names=list(names.values()))
    found = {item["Name"]: item["Value"] for item in answer["Parameters"]}
    return {place: found[name] for place, name in names.items() if name in found}
