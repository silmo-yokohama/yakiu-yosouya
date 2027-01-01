# 仕様: PRC-estimate
from dataclasses import replace

import pytest

from yakiu.domain.estimate import Estimate, Material, Sample, TeamSheet, estimate, fill

# 平均のチーム。先発は6回を投げる
EVEN = TeamSheet(attack=0, defence=0, starter_index=100, starter_innings=6)


def parts(found: Estimate) -> dict[Material, tuple[float, float]]:
    return {x.material: (round(x.home, 6), round(x.visitor, 6)) for x in found.parts}


def test_差がなければホームの0点2だけが残る() -> None:
    found = estimate(4, EVEN, EVEN, park=1)
    assert parts(found) == {
        Material.TEAM: (0, 0),
        Material.STARTER: (0, 0),
        Material.PARK: (0.2, 0),
        Material.ABSENCE: (0, 0),
    }
    assert (found.home, found.visitor) == pytest.approx((4.2, 4))


def test_打線は平均との差の半分だけ信じる() -> None:
    found = estimate(4, replace(EVEN, attack=0.6), replace(EVEN, attack=-0.4), park=1)
    assert parts(found)[Material.TEAM] == (0.3, -0.2)


def test_相手の失点の多さは先発が降りたあとの回のぶんだけ足す() -> None:
    # 0.9点 × 50% × 9回のうち3回
    found = estimate(4, EVEN, replace(EVEN, defence=0.9), park=1)
    assert parts(found)[Material.TEAM] == (0.15, 0)
    complete = replace(EVEN, defence=0.9, starter_innings=9)
    assert parts(estimate(4, EVEN, complete, park=1))[Material.TEAM] == (0, 0)


def test_よい先発は相手の得点を減らす() -> None:
    # 4点 × 20% × 9回のうち6回 × 50%
    found = estimate(4, replace(EVEN, starter_index=80), EVEN, park=1)
    assert parts(found)[Material.STARTER] == (0, -0.266667)


def test_球場は両チームに25パーセントだけ掛ける() -> None:
    found = estimate(4, EVEN, EVEN, park=1.2)
    assert parts(found)[Material.PARK] == (0.4, 0.2)


def test_主力が抜けて代わりが出ると0点14減る() -> None:
    # WAR 4 の選手が143試合ぶん抜け、WAR 0 の選手が代わりに出る
    found = estimate(4, replace(EVEN, absence=-4 / 143), EVEN, park=1)
    assert parts(found)[Material.ABSENCE] == (-0.13986, 0)


@pytest.mark.parametrize(
    ("home", "material", "limit"),
    [
        (replace(EVEN, attack=9), Material.TEAM, 0.8),
        (replace(EVEN, defence=-9), Material.TEAM, 0.2),
        (replace(EVEN, starter_index=1), Material.STARTER, 0.5),
        (replace(EVEN, absence=1), Material.ABSENCE, 0.3),
    ],
)
def test_両チームの差は上限で止まる(home: TeamSheet, material: Material, limit: float) -> None:
    ahead = parts(estimate(4, home, EVEN, park=1))[material]
    assert ahead[0] - ahead[1] == pytest.approx(limit)
    behind = parts(estimate(4, EVEN, home, park=1))[material]
    assert behind[1] - behind[0] == pytest.approx(limit)


def test_ちょうど上限なら変えない() -> None:
    found = estimate(4, replace(EVEN, attack=0.8), replace(EVEN, attack=-0.8), park=1)
    assert parts(found)[Material.TEAM] == (0.4, -0.4)


@pytest.mark.parametrize(
    ("this", "last", "expected", "uses_last"),
    [
        # 100回に足りないぶんは、リーグ平均の100とみなす
        (Sample(80, 50), None, 90, False),
        (Sample(80, 100), None, 80, False),
        (Sample(80, 150), None, 80, False),
        # 今季が足りなければ、昨季で埋める
        (Sample(80, 50), Sample(60, 50), 70, True),
        (Sample(80, 50), Sample(60, 180), 70, True),
        (Sample(80, 99), Sample(60, 180), 79.8, True),
        (Sample(80, 100), Sample(60, 180), 80, False),
        (Sample(80, 20), Sample(60, 30), 84, True),
        (None, Sample(60, 180), 60, True),
        (None, Sample(60, 0), 100, False),
        (None, None, 100, False),
    ],
)
def test_先発の力は100回まで記録を使う(
    this: Sample | None,
    last: Sample | None,
    expected: float,
    uses_last: bool,  # noqa: FBT001 表の値のため
) -> None:
    found = fill(100, this, last)
    assert found.value == pytest.approx(expected)
    assert found.uses_last is uses_last
