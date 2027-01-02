# 仕様: PRC-backfill
# 設計: ARC-services
from io import BytesIO

import pytest
from botocore.exceptions import ClientError

from yakiu.store.copies import Body, Copies


class Shelf:
    """S3 の返す形をまねたもの。"""

    def __init__(self, refusal: str = "NoSuchKey") -> None:
        self.files: dict[tuple[str, str], bytes] = {}
        self.refusal = refusal

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, Body]:  # noqa: N803 AWS の名前
        if (Bucket, Key) not in self.files:
            raise ClientError({"Error": {"Code": self.refusal, "Message": "見本"}}, "GetObject")
        return {"Body": BytesIO(self.files[Bucket, Key])}

    def put_object(self, *, Bucket: str, Key: str, Body: bytes) -> object:  # noqa: N803 AWS の名前
        self.files[Bucket, Key] = Body
        return {}


def test_置いた写しを同じ形で読める() -> None:
    shelf = Shelf()
    Copies(shelf, "見本の置き場").write("a/b.html", "架空の見本")
    assert Copies(shelf, "見本の置き場").read("a/b.html") == "架空の見本"


def test_置いていない写しは空になる() -> None:
    assert Copies(Shelf(), "見本の置き場").read("a/b.html") is None


def test_読む権限がないときは置いていないと見なさない() -> None:
    with pytest.raises(ClientError):
        Copies(Shelf("AccessDenied"), "見本の置き場").read("a/b.html")
