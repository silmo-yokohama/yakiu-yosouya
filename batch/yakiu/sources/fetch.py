# 仕様: PRC-materials, PRC-pitches, PRC-trouble
# 設計: ARC-services
"""取得元のページを1枚ずつ、間を空けて取る。やり直しはしない。"""

from collections.abc import Callable
from dataclasses import dataclass, field
from http.client import HTTPException, HTTPSConnection
from typing import Protocol

NPB_HOST = "npb.jp"
TIMEOUT_SECONDS = 30
# 相手のサーバーに続けて負担をかけないための間隔（ARC-services）
INTERVAL_SECONDS = 5.0
OK = 200
# ページがない
NOT_FOUND = 404
# 1枚の大きさの上限。今のページは、大きくても数百KB
MAX_BYTES = 10_000_000
# 読むなと言われたと見る返事。ほかの失敗は、落ちているだけかもしれない
REFUSALS = frozenset({401, 403, 429, 451})


class FetchError(RuntimeError):
    """ページを取れない。落ちているか、断られている。その回の更新を止める。"""

    def __init__(self, message: str, status: int | None = None, location: str = "") -> None:
        super().__init__(message)
        # つながらなかったときは空
        self.status = status
        # 転送しようとした先。転送でなければ空
        self.location = location


class PageLimitError(RuntimeError):
    """決めた枚数まで取った。この回は、ここで取るのをやめる。"""


@dataclass(frozen=True, slots=True)
class Reply:
    """取得元の返事。location は、転送しようとした先。"""

    status: int
    body: bytes
    location: str = ""


def open_page(host: str, path: str) -> Reply:
    """1枚を取る。転送先は追わない。"""
    connection = HTTPSConnection(host, timeout=TIMEOUT_SECONDS)
    try:
        connection.request("GET", path, headers={"User-Agent": "Mozilla/5.0 (compatible)"})
        response = connection.getresponse()
        return Reply(
            response.status, response.read(MAX_BYTES + 1), response.getheader("Location", "")
        )
    finally:
        connection.close()


class Opener(Protocol):
    def __call__(self, host: str, path: str) -> Reply: ...


@dataclass(slots=True)
class Pages:
    """1つの取得元のページを取る窓口。枚数の上限を超えて取らない。"""

    host: str
    limit: int
    sleep: Callable[[float], None]
    opener: Opener = open_page
    taken: int = field(default=0, init=False)

    def __call__(self, path: str) -> str:
        if self.taken >= self.limit:
            message = f"{self.limit}枚まで取った"
            raise PageLimitError(message)
        if self.taken:
            self.sleep(INTERVAL_SECONDS)
        self.taken += 1
        try:
            reply = self.opener(self.host, path)
        except (OSError, HTTPException) as error:
            message = f"{path} につながらない"
            raise FetchError(message) from error
        if reply.status != OK:
            message = f"{path} が {reply.status} を返した"
            raise FetchError(message, reply.status, reply.location)
        if len(reply.body) > MAX_BYTES:
            message = f"{path} が大きすぎる"
            raise FetchError(message)
        try:
            return reply.body.decode("utf-8")
        except UnicodeDecodeError as error:
            message = f"{path} の文字を読めない"
            raise FetchError(message) from error
