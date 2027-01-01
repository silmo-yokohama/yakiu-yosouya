# 仕様: PRC-budget
import pytest

from yakiu.domain.usage import Place, Usage, reasons_to_stop

GIGA = 1_000_000_000


def used(stg: float, prod: float, *, stg_gb: float = 0, prod_gb: float = 0) -> dict[Place, Usage]:
    return {
        Place.STAGING: Usage(stg, stg_gb * GIGA),
        Place.PRODUCTION: Usage(prod, prod_gb * GIGA),
    }


@pytest.mark.parametrize(("prod", "stops"), [(60_000, False), (60_001, True)])
def test_本番と検証環境を足して無料の量の7割を超えたら止める(prod: float, *, stops: bool) -> None:
    assert bool(reasons_to_stop(Place.PRODUCTION, used(10_000, prod))) is stops


@pytest.mark.parametrize(("stg", "stops"), [(19_999, False), (20_000, True)])
def test_検証環境は無料の量の2割を使ったところで止まる(stg: float, *, stops: bool) -> None:
    assert bool(reasons_to_stop(Place.STAGING, used(stg, 0))) is stops


def test_検証環境が2割を使っても本番は止まらない() -> None:
    assert reasons_to_stop(Place.PRODUCTION, used(20_000, 0)) == []


def test_本番が使いすぎたら検証環境も止まる() -> None:
    assert reasons_to_stop(Place.STAGING, used(0, 70_001))


@pytest.mark.parametrize(("prod_gb", "stops"), [(0.7, False), (0.71, True)])
def test_置いてある量も同じ割合で止める(prod_gb: float, *, stops: bool) -> None:
    assert bool(reasons_to_stop(Place.PRODUCTION, used(0, 0, prod_gb=prod_gb))) is stops


def test_線を下げて試すと少ない量でも止まる() -> None:
    assert reasons_to_stop(Place.PRODUCTION, used(0, 1), share=0)


def test_線は決めた割合より上げられない() -> None:
    assert reasons_to_stop(Place.PRODUCTION, used(0, 70_001), share=5)


@pytest.mark.parametrize("share", [float("nan"), -0.1])
def test_線の下げ方が数でないか負なら断る(share: float) -> None:
    with pytest.raises(ValueError, match="0以上"):
        reasons_to_stop(Place.PRODUCTION, used(0, 0), share=share)
