# 仕様: PRC-materials, PRC-backfill
# 設計: DAT-past
from datetime import date

import pytest

from yakiu.domain.duels import (
    Ledger,
    PastGame,
    PitcherYear,
    WinLoss,
    YearTotal,
    duel_text,
    full_name,
    ground_text,
    meeting_text,
    season_of,
)

NAMES = ["見本 太郎", "架空 一郎", "架空 二郎", "見本山 三郎", "サンプル"]


@pytest.mark.parametrize(
    ("short", "full"),
    [
        ("見本", "見本 太郎"),
        ("見本山", "見本山 三郎"),
        ("架空一", "架空 一郎"),
        ("架空", None),
        ("サンプル", "サンプル"),
        ("見本太郎", "見本 太郎"),
        ("別人", None),
    ],
)
def test_短い名前から1人に決まるときだけ選ぶ(short: str, full: str | None) -> None:
    assert full_name(short, NAMES) == full


def _game(  # noqa: PLR0913 架空の試合を1行で書くため
    year: int,
    score: tuple[int, int],
    winner: str = "",
    loser: str = "",
    *,
    home: str = "a",
    visitor: str = "b",
    place: str = "見本球場",
) -> PastGame:
    return PastGame("見本", date(year, 5, 1), home, visitor, place, *score, winner, loser)


def _season(*games: PastGame, home: WinLoss, visitor: WinLoss) -> Ledger:
    totals = {
        "a": [YearTotal("見本 太郎", *home)],
        "b": [YearTotal("架空 一郎", *visitor)],
    }
    return season_of(2031, games, totals)


def test_勝った側と負けた側の投手を姓名に直し合計を確かめる() -> None:
    found = _season(
        _game(2031, (2, 1), "見本", "架空"),
        _game(2031, (0, 3), "架空", "見本"),
        _game(2031, (1, 1)),
        home=(1, 1),
        visitor=(1, 1),
    )
    assert [(x.winner, x.loser) for x in found.games] == [
        ("見本 太郎", "架空 一郎"),
        ("架空 一郎", "見本 太郎"),
        ("", ""),
    ]
    assert all(x.sure for x in found.years)


def test_1年の合計と合わない投手に印を付ける() -> None:
    found = _season(_game(2031, (2, 1), "見本", "架空"), home=(2, 0), visitor=(0, 1))
    assert {x.name: x.sure for x in found.years} == {"見本 太郎": False, "架空 一郎": True}


def _year(season: int, name: str = "見本 太郎", *, sure: bool = True) -> PitcherYear:
    return PitcherYear(season, "a", name, sure)


def _won(year: int, **at: str) -> PastGame:
    return _game(year, (2, 1), "見本 太郎", "相手 投手", **at)


def _lost(year: int, **at: str) -> PastGame:
    return _game(year, (1, 2), "相手 投手", "見本 太郎", **at)


LEDGER = Ledger(
    (
        _won(2031),
        _won(2031, place="別の球場"),
        _won(2031, visitor="c"),
        _lost(2032),
        _game(2032, (1, 1)),
    ),
    (_year(2030, "別の 投手"), _year(2031), _year(2032)),
)


def _text(ledger: Ledger = LEDGER, name: str = "見本 太郎", season: int = 2033) -> str | None:
    return duel_text(ledger, season, "a", name, "b")


def test_投げた年の範囲と通した勝敗と年ごとの勝敗を書く() -> None:
    assert _text() == (
        "2031年から2032年までで2勝1敗で勝ち越し（救援の試合も含む）。2031年は2勝0敗、2032年は0勝1敗"
    )


def test_球場ごとの勝敗は相手を問わずに数える() -> None:
    text = ground_text(LEDGER, 2033, "a", "見本 太郎", "見本球場")
    assert text
    assert text.startswith("2031年から2032年までで2勝1敗で勝ち越し")
    assert ground_text(LEDGER, 2033, "a", "見本 太郎", "別の球場") is None


def test_その年より後の勝敗は混ぜない() -> None:
    text = _text(season=2032)
    assert text
    assert text.startswith("2031年で2勝0敗")
    assert _text(season=2031) is None


def test_合計の合わない年があるか勝ち負けが少なければ話にしない() -> None:
    assert _text(Ledger(LEDGER.games, (_year(2031), _year(2032, sure=False)))) is None
    assert _text(Ledger((_won(2031),), (_year(2031),))) is None


def test_球団を移った投手はその年にいた球団の試合だけを数える() -> None:
    moved = (PitcherYear(2031, "c", "見本 太郎", sure=True), _year(2032))
    before = _game(2031, (2, 1), "見本 太郎", "相手 投手", home="c")
    # 移る前の年に今の球団で勝ったのは、同じ名前の別の人とみる
    ledger = Ledger((before, before, _won(2031), _lost(2032)), moved)
    text = _text(ledger)
    assert text
    assert text.endswith("2031年は2勝0敗、2032年は0勝1敗")


def test_昨季の試しでは短い名前をその年の一覧から直す() -> None:
    now = Ledger(LEDGER.games, (*LEDGER.years, _year(2033)))
    assert _text(now, name="見本")
    twins = Ledger(LEDGER.games, (*now.years, _year(2033, "見本 次郎")))
    assert _text(twins, name="見本") is None
    # その年の一覧がなければ、短い名前のままでは別の人かもしれないので話にしない
    assert _text(name="見本") is None


@pytest.mark.parametrize(
    ("games", "found"),
    [
        ([_won(2031), _won(2031), _lost(2031)], "2勝1敗で勝ち越し"),
        ([_won(2031), _lost(2031), _lost(2031)], "1勝2敗で負け越し"),
        ([_won(2031), _lost(2031)], "1勝1敗で五分"),
    ],
)
def test_勝ち越しか負け越しかをプログラムが書く(games: list[PastGame], found: str) -> None:
    text = _text(Ledger(tuple(games), (_year(2031),)))
    assert text
    assert f"{found}（" in text


def test_球団どうしの対戦は前の年と通しを書く() -> None:
    assert meeting_text(LEDGER, 2033, "b", "a") == (
        "2032年は1勝0敗1分で勝ち越し。2031年から2032年までで1勝2敗1分で負け越し"
    )
    assert meeting_text(LEDGER, 2032, "a", "b") == "2031年は2勝0敗0分で勝ち越し"
    assert meeting_text(LEDGER, 2031, "a", "b") is None
