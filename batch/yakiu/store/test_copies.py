# 仕様: PRC-backfill
# 設計: ARC-services
from io import BytesIO
from typing import TYPE_CHECKING, cast

import pytest
from botocore.exceptions import ClientError

from yakiu.store.copies import ROUTINE_FILE, SITE_FILE, SWITCHES_FILE, Body, Copies, find_bucket

if TYPE_CHECKING:
    from types_boto3_ssm import SSMClient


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


def test_組み立てに渡すデータの名前は組み立ての側と同じ() -> None:
    # infra/build/data.test.ts も、同じ3つの文字で確かめている
    names = ("site.json", "switches.json", "routine.json")
    assert names == (SITE_FILE, SWITCHES_FILE, ROUTINE_FILE)


class Parameters:
    def get_parameters(self, Names: list[str]) -> dict[str, object]:  # noqa: N803 AWS の名前
        return {"Parameters": [{"Name": x, "Value": "見本の置き場"} for x in Names if x == "ある"]}


def test_写しの置き場の名前はまだ書いていなければ空になる() -> None:
    ssm = cast("SSMClient", Parameters())
    assert find_bucket(ssm, "ある") == "見本の置き場"
    assert find_bucket(ssm, "ない") is None
    assert find_bucket(ssm, None) is None
