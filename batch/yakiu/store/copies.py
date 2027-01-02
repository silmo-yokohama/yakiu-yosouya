# 仕様: PRC-backfill
# 設計: ARC-services
"""取得したページの写しと、ページの組み立てに渡すデータを、公開しない S3 に置く、読む。"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from botocore.exceptions import ClientError

if TYPE_CHECKING:
    from types_boto3_ssm import SSMClient

ENCODING = "utf-8"
# 組み立ての側（infra/build/data.mjs）も、この2つの名前で読む
SITE_FILE = "site.json"
SWITCHES_FILE = "switches.json"


class Body(Protocol):
    def read(self) -> bytes: ...


class Bucket(Protocol):
    """S3 とのやりとりのうち、ここで使う分。"""

    # 名前は AWS の決めたもの
    def get_object(self, *, Bucket: str, Key: str) -> Mapping[str, Body]: ...  # noqa: N803
    def put_object(self, *, Bucket: str, Key: str, Body: bytes) -> object: ...  # noqa: N803


@dataclass(frozen=True, slots=True)
class Copies:
    client: Bucket
    bucket: str

    def read(self, name: str) -> str | None:
        """置いてなければ空。権限がないときなど、ほかの失敗は例外のまま上げる。"""
        try:
            answer = self.client.get_object(Bucket=self.bucket, Key=name)
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") == "NoSuchKey":
                return None
            raise
        return answer["Body"].read().decode(ENCODING)

    def write(self, name: str, text: str) -> None:
        self.client.put_object(Bucket=self.bucket, Key=name, Body=text.encode(ENCODING))


def find_bucket(ssm: "SSMClient", name: str | None) -> str | None:
    """写しの置き場の名前を、本番が書いた所から読む。まだ書いていなければ空。"""
    if name is None:
        return None
    found = ssm.get_parameters(Names=[name])["Parameters"]
    return found[0]["Value"] if found else None


def put_data(client: Bucket, bucket: str, name: str, text: str) -> None:
    """組み立てに渡すデータを、前の分と入れ替える。"""
    client.put_object(Bucket=bucket, Key=name, Body=text.encode(ENCODING))
