# 仕様: PRC-materials, PRC-backfill
# 設計: DAT-duels
from collections.abc import Mapping

import pytest

from yakiu.domain.duels import (
    BAD,
    GOOD,
    UNSURE,
    Decided,
    PitcherYear,
    WinLoss,
    YearTotal,
    duel_text,
    full_name,
    pitcher_years,
    verdict,
)
from yakiu.domain.scoring import Score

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


def _years(*games: Decided, **wins: tuple[int, int]) -> dict[str, Mapping[str, WinLoss] | None]:
    home = [YearTotal("見本 太郎", *wins.get("home", (0, 0)))]
    visitor = [YearTotal("架空 一郎", *wins.get("visitor", (0, 0)))]
    return {x.name: x.duels for x in pitcher_years(2031, games, {"a": home, "b": visitor})}


def test_勝った側と負けた側の投手に相手チームごとに数える() -> None:
    games = (
        Decided("a", "b", Score(2, 1), "見本", "架空"),
        Decided("b", "a", Score(3, 0), "架空", "見本"),
        Decided("a", "b", Score(1, 1), "", ""),
    )
    found = _years(*games, home=(1, 1), visitor=(1, 1))
    assert found == {"見本 太郎": {"b": (1, 1)}, "架空 一郎": {"a": (1, 1)}}


def test_1年の合計と合わない投手の年は分からないことにする() -> None:
    found = _years(Decided("a", "b", Score(2, 1), "見本", "架空"), home=(2, 0), visitor=(0, 1))
    assert found == {"見本 太郎": None, "架空 一郎": {"a": (0, 1)}}


def _text(*years: PitcherYear, name: str = "見本 太郎", season: int = 2033) -> str | None:
    return duel_text(years, season, "a", name, "b")


def _one(season: int, duels: Mapping[str, WinLoss] | None, name: str = "見本 太郎") -> PitcherYear:
    return PitcherYear(season, "a", name, duels)


def test_年の範囲と通した勝敗と年ごとの勝敗を書く() -> None:
    text = _text(_one(2031, {"b": (2, 0), "c": (1, 1)}), _one(2032, {"b": (0, 1)}))
    assert text == (
        "2031年から2032年までで2勝1敗（救援の試合も含む）。2031年は2勝0敗、2032年は0勝1敗。"
        + UNSURE
    )


def test_その年より後の勝敗は混ぜない() -> None:
    years = (_one(2031, {"b": (2, 0)}), _one(2032, {"b": (0, 9)}))
    text = _text(*years, season=2032)
    assert text
    assert text.startswith("2031年で2勝0敗")
    assert _text(*years, season=2031) is None


def test_年の範囲はその投手が投げた年だけにする() -> None:
    text = _text(_one(2030, {}, "別の 投手"), _one(2031, {"b": (2, 0)}), _one(2032, {}))
    assert text
    assert text.startswith("2031年から2032年までで2勝0敗")


def test_分からない年があるか勝ち負けが少なければ話にしない() -> None:
    assert _text(_one(2031, {"b": (5, 0)}), _one(2032, None)) is None
    assert _text(_one(2031, {"b": (1, 0)})) is None


def test_昨季の試しでは短い名前をその年の一覧から直す() -> None:
    before = _one(2032, {"b": (3, 0)})
    now = _one(2033, {"b": (9, 9)})
    assert _text(before, now, name="見本")
    assert _text(before, now, _one(2033, {}, "見本 次郎"), name="見本") is None
    # その年の一覧がなければ、短い名前のままでは別の人かもしれないので話にしない
    assert _text(before, name="見本") is None


@pytest.mark.parametrize(
    ("years", "others", "found"),
    [
        ([(3, 0), (4, 0)], (10, 10), GOOD),
        ([(0, 3), (0, 4)], (10, 10), BAD),
        # ほかの相手に負けてばかりなら5連勝は珍しいが、数が足りない
        ([(5, 0)], (0, 20), UNSURE),
        ([(6, 0)], (0, 20), GOOD),
        ([(6, 0)], (10, 10), GOOD),
        # ほかの相手との勝ち負けがなければ、五分とみなす
        ([(6, 0)], (0, 0), GOOD),
        # よく勝つ投手なら、珍しい偏りではない
        ([(3, 0), (4, 0)], (40, 10), UNSURE),
        # 年で傾向が違う
        ([(9, 0), (0, 1)], (10, 10), UNSURE),
        ([(0, 9), (1, 0)], (10, 10), UNSURE),
    ],
)
def test_数が足りて珍しい偏りで年の傾向がそろうときだけ言い切る(
    years: list[WinLoss], others: WinLoss, found: str
) -> None:
    assert verdict(years, others) == found
