# 仕様: PRC-materials, PRC-trouble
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


class FetchError(RuntimeError):
    """ページを取れない。落ちているか、断られている。その回の更新を止める。"""


class PageLimitError(RuntimeError):
    """決めた枚数まで取った。この回は、ここで取るのをやめる。"""


def open_page(host: str, path: str) -> tuple[int, bytes]:
    """1枚を取る。転送先は追わない。"""
    connection = HTTPSConnection(host, timeout=TIMEOUT_SECONDS)
    try:
        connection.request("GET", path, headers={"User-Agent": "Mozilla/5.0 (compatible)"})
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


class Opener(Protocol):
    def __call__(self, host: str, path: str) -> tuple[int, bytes]: ...


@dataclass(slots=True)
class NpbPages:
    """NPB公式のページを取る窓口。枚数の上限を超えて取らない。"""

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
            status, body = self.opener(NPB_HOST, path)
        except (OSError, HTTPException) as error:
            message = f"{path} につながらない"
            raise FetchError(message) from error
        if status != OK:
            message = f"{path} が {status} を返した"
            raise FetchError(message)
        try:
            return body.decode("utf-8")
        except UnicodeDecodeError as error:
            message = f"{path} の文字を読めない"
            raise FetchError(message) from error
