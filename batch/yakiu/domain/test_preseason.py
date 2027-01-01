# 仕様: PRC-preseason
# 架空の見本。得点、失点、勝率は、どれも作り物
from dataclasses import replace
from random import Random

import pytest

from yakiu.domain.preseason import (
    TeamMaterial,
    finish_shares,
    forecast,
    key_player_effect,
    league_factors,
    runs_rate,
)

EVEN = TeamMaterial(500, 500, moves=0, age=0, dh=None, farm=(0.5, 0.5))
TEAMS = ("t", "g", "db", "c", "s", "d")


def league(**changed: TeamMaterial) -> dict[str, TeamMaterial]:
    return {team: changed.get(team, EVEN) for team in TEAMS}


def dice() -> Random:
    return Random(1)  # noqa: S311 秘密には使わない


def test_得点と失点が同じなら勝率は5割() -> None:
    assert runs_rate(480, 480) == 0.5


def test_勝率の見込みは得点と失点の比の183乗で出す() -> None:
    assert runs_rate(600, 500) == pytest.approx(600**1.83 / (600**1.83 + 500**1.83))


def test_得点と失点を入れ替えると勝率の5割との差が逆になる() -> None:
    assert runs_rate(600, 450) + runs_rate(450, 600) == pytest.approx(1)


def test_前の年の差は58パーセントだけ翌年に残す() -> None:
    base = league_factors(league(t=replace(EVEN, runs_for=600)))["t"].base
    assert base == pytest.approx((600**1.83 / (600**1.83 + 500**1.83) - 0.5) * 0.58 * 140)


def test_出入りと年齢はリーグの平均との差の半分を足す() -> None:
    factors = league_factors(league(t=replace(EVEN, moves=6, age=-3)))
    # 6球団の平均は、出入りが1、年齢が-0.5
    assert factors["t"].moves == pytest.approx(2.5)
    assert factors["g"].moves == pytest.approx(-0.5)
    assert factors["t"].age == pytest.approx(-1.25)


def test_DHは6球団の平均との差を全部足す() -> None:
    materials = {team: replace(EVEN, dh=1.0) for team in TEAMS} | {"t": replace(EVEN, dh=2.2)}
    assert league_factors(materials)["t"].dh == pytest.approx(1.0)


def test_DHがもとからあるリーグの内訳は空にする() -> None:
    assert league_factors(league())["t"].dh is None


def test_DHの材料が一部の球団だけなら止まる() -> None:
    with pytest.raises(ValueError, match="DH"):
        league_factors(league(t=replace(EVEN, dh=1.0)))


def test_二軍は2年の平均の5割との差に012を掛ける() -> None:
    factors = league_factors(league(t=replace(EVEN, farm=(0.6, 0.55))))
    assert factors["t"].farm == pytest.approx(0.075 * 0.12 * 140)


def test_出入りなどは5割へ寄せたあとの値に足す() -> None:
    [top, *_] = forecast(league(t=replace(EVEN, moves=12)), dice(), trials=10)
    # 平均2との差10の半分が、寄せられずにそのまま乗る
    assert top.team == "t"
    assert top.expected_wins == pytest.approx(75)
    assert (top.wins, top.losses) == (75, 65)


def test_順位の割合は球団ごとにちょうど100になる() -> None:
    for each in forecast(league(t=replace(EVEN, runs_for=650)), dice(), trials=300):
        assert sum(each.finish) == 100
        assert len(each.finish) == 6


def test_並びは勝ちの見込みが多い順にする() -> None:
    materials = league(s=replace(EVEN, runs_for=640), d=replace(EVEN, runs_against=640))
    order = [each.team for each in forecast(materials, dice(), trials=10)]
    assert (order[0], order[-1]) == ("s", "d")


def test_同じ種なら同じ答えになる() -> None:
    assert forecast(league(), dice(), trials=50) == forecast(league(), dice(), trials=50)


def test_同じ力の球団はどれも6分の1ずつになる() -> None:
    shares = finish_shares([70.0] * 6, dice(), trials=6000)
    assert all(share == pytest.approx(1 / 6, abs=0.03) for row in shares for share in row)


def test_勝ちが多い球団ほど優勝の割合が高い() -> None:
    shares = finish_shares([86, 74, 73, 66, 63, 60], dice(), trials=4000)
    titles = [row[0] for row in shares]
    assert titles == sorted(titles, reverse=True)
    # 力の見込みが外れる幅も入れるので、12勝の差があっても決まりにはならない
    assert 0.7 < titles[0] < 0.85


def test_キーマンが良い年なら優勝の割合と順位が上がる() -> None:
    before = forecast(league(t=replace(EVEN, runs_for=530)), dice(), trials=2000)
    effect = key_player_effect(before, "g", 6.0, dice(), trials=2000)
    assert effect.added_wins == 6.0
    assert effect.title[1] > effect.title[0]
    assert effect.top3[1] > effect.top3[0]
    assert effect.rank[1] == 1


def test_得点が0なら止まる() -> None:
    with pytest.raises(ValueError, match="1以上"):
        runs_rate(0, 500)
