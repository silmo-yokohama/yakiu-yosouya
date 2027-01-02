# 仕様: PRC-standings
from collections.abc import Sequence
from datetime import timedelta

from tests.records import OPENING, record
from yakiu.domain.game import GameRecord
from yakiu.domain.league import league_facts
from yakiu.domain.teams import LEAGUE_OF, League

CENTRAL = [x for x, league in LEAGUE_OF.items() if league is League.CENTRAL]


def test_一言の材料に差の動きと続きを入れる() -> None:
    games = [record(0, "t", "g", (1, 0)), *(record(20 + x, "g", "t", (2, 1)) for x in range(3))]
    day = OPENING + timedelta(days=22)
    facts = league_facts(games, CENTRAL, League.CENTRAL, day)
    (giants,) = (x.text for x in facts if "巨人" in x.text)
    (tigers,) = (x.text for x in facts if "阪神" in x.text)
    assert "直近3試合は3勝0敗、得点6点、失点3点。3連勝中" in giants
    assert "首位と2ゲーム差（2週間前は0ゲーム差）" in tigers
    assert "決まった" not in "".join(x.text for x in facts)


def _text(games: Sequence[GameRecord], team: str, offset: int) -> str:
    facts = league_facts(games, CENTRAL, League.CENTRAL, OPENING + timedelta(days=offset))
    return next(x.text for x in facts if team in x.text)


def test_続きは直近10試合や2週間で切らずに数える() -> None:
    games = [record(x, "t", "g", (1, 0)) for x in range(8)]
    games += [record(30 + x, "t", "g", (1, 0)) for x in range(4)]
    assert "12連勝中" in _text(games, "阪神", 33)
    assert "12連敗中" in _text(games, "巨人", 33)


def test_引き分けは続きを切らず1つだけなら続きと言わない() -> None:
    games = [record(x, "t", "g", score) for x, score in enumerate([(1, 0), (2, 2), (1, 0)])]
    assert "2連勝中" in _text(games, "阪神", 2)
    assert "連敗" not in _text([*games, record(3, "t", "g", (0, 1))], "阪神", 3)


def test_決まったと書くのは決まった日だけ() -> None:
    # 143試合の全部に勝つと、最後まで待たずに優勝が決まる
    games = [
        record(x, "t", other, (1, 0))
        for x, other in enumerate(y for _ in range(29) for y in CENTRAL if y != "t")
    ][:143]
    days = [x for x in range(143) if "優勝が決まった" in _text(games, "阪神", x)]
    assert len(days) == 1


def test_その日より後に終わった試合は使わない() -> None:
    games = [record(x, "t", "g", (1, 0)) for x in range(4)]
    later = [record(4, "g", "t", (9, 0)), record(3, "g", "t", (9, 0), ended=5)]
    assert _text([*games, *later], "阪神", 3) == _text(games, "阪神", 3)
