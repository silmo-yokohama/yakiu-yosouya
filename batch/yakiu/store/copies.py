# 仕様: PRC-backfill
# 設計: ARC-services
"""取得したページの写しを、公開しない S3 に置く、読む。"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from botocore.exceptions import ClientError

ENCODING = "utf-8"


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
