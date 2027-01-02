# 仕様: PRC-materials
# 設計: ARC-services, DAT-games
"""NPB公式の、試合と選手のページの住所。作り方と読み方を、ここだけに書く。"""

import re
from datetime import date
from urllib.parse import urlsplit

from yakiu.domain.game import GameKey
from yakiu.sources.fetch import NPB_HOST

_GAME = re.compile(r"/scores/(\d{4})/(\d{2})(\d{2})/([a-z]+)-([a-z]+)-(\d+)/")
_PLAYER = re.compile(r"/bis/players/([0-9]+)\.html")


def game_path(key: GameKey) -> str:
    day = key.game_date
    return f"/scores/{day.year}/{day:%m%d}/{key.home}-{key.visitor}-{key.round_no:02}/"


def read_game_path(path: str) -> GameKey | None:
    """住所から試合を決める。試合のページの住所でなければ空。"""
    found = _GAME.fullmatch(path)
    if not found:
        return None
    try:
        day = date(int(found[1]), int(found[2]), int(found[3]))
    except ValueError:
        return None
    return GameKey(day, found[4], found[5], int(found[6]))


def player_path(player_id: str) -> str:
    return f"/bis/players/{player_id}.html"


def read_player_path(path: str) -> str | None:
    """住所から選手の番号を取る。選手のページの住所でなければ空。"""
    found = _PLAYER.fullmatch(path)
    return found[1] if found else None


def read_player_link(link: str) -> str | None:
    """リンクの先から選手の番号を取る。住所だけの形と、サイトの名前から始まる形の両方を読む。"""
    found = urlsplit(link)
    return read_player_path(found.path) if found.netloc in {"", NPB_HOST} else None
