# 仕様: PRC-materials
# 設計: ARC-services, DAT-games
import pytest

from tests.samples import DAY
from yakiu.domain.game import GameKey
from yakiu.sources.npb_paths import game_path, read_game_path, read_player_path


def test_作った住所を読むと同じ試合に戻る() -> None:
    key = GameKey(DAY, "kmm", "ymn", 4)
    assert game_path(key) == "/scores/2031/0503/kmm-ymn-04/"
    assert read_game_path(game_path(key)) == key


@pytest.mark.parametrize(
    "path", ["", "/scores/2031/0503/", "/scores/2031/1399/kmm-ymn-04/", "/x/2031/0503/kmm-ymn-04/"]
)
def test_試合の住所でなければ空になる(path: str) -> None:
    assert read_game_path(path) is None


def test_選手の番号を読む() -> None:
    assert read_player_path("/bis/players/12.html") == "12"
    assert read_player_path("/bis/players/") is None
