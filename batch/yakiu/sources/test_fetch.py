# 仕様: PRC-materials, PRC-trouble
# 設計: ARC-services
import pytest

from yakiu.sources.fetch import (
    INTERVAL_SECONDS,
    MAX_BYTES,
    NPB_HOST,
    FetchError,
    PageLimitError,
    Pages,
    Reply,
)


class FakeSite:
    """架空の見本を返す取得元。"""

    def __init__(self, status: int = 200) -> None:
        self.status = status
        self.asked: list[str] = []

    def __call__(self, host: str, path: str) -> Reply:
        self.asked.append(host + path)
        return Reply(self.status, "架空の見本".encode(), "/見本")


def test_2枚目から間を空けて取る() -> None:
    waits: list[float] = []
    pages = Pages(NPB_HOST, limit=3, sleep=waits.append, opener=FakeSite())
    assert pages("/a") == "架空の見本"
    assert waits == []
    pages("/b")
    assert waits == [INTERVAL_SECONDS]


def test_決めた枚数を超えて取らない() -> None:
    site = FakeSite()
    pages = Pages(NPB_HOST, limit=1, sleep=lambda _: None, opener=site)
    pages("/a")
    with pytest.raises(PageLimitError):
        pages("/b")
    assert site.asked == ["npb.jp/a"]


@pytest.mark.parametrize("status", [301, 403, 404, 500])
def test_断られたらやり直さずに失敗する(status: int) -> None:
    site = FakeSite(status)
    with pytest.raises(FetchError) as error:
        Pages(NPB_HOST, limit=5, sleep=lambda _: None, opener=site)("/a")
    assert len(site.asked) == 1
    assert (error.value.status, error.value.location) == (status, "/見本")


def test_つながらなければ失敗する() -> None:
    def broken(host: str, path: str) -> Reply:
        raise TimeoutError(host, path)

    with pytest.raises(FetchError):
        Pages(NPB_HOST, limit=5, sleep=lambda _: None, opener=broken)("/a")


def test_文字を読めないページは取れなかったと見なす() -> None:
    with pytest.raises(FetchError):
        Pages(NPB_HOST, 1, lambda _: None, lambda _host, _path: Reply(200, b"\xff"))("/a")


def test_大きすぎるページは取れなかったと見なす() -> None:
    body = b"a" * (MAX_BYTES + 1)
    with pytest.raises(FetchError):
        Pages(NPB_HOST, 1, lambda _: None, lambda _host, _path: Reply(200, body))("/a")
