# 仕様: PRC-budget
# 設計: ARC-services, ARC-guards
"""AI の文に使った額と、額に応じた書き方。額は、100万分の1ドルの整数で数える。"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction
from math import ceil

from yakiu.domain.usage import Place

MAIN_MODEL = "claude-opus-5-6"
# 80ドルを超えた日に使う。軽いモデルを使うかは、費用の検証の結果で決める（docs/roadmap.md）
LIGHT_MODEL = "claude-sonnet-5-6"
DOLLAR = 1_000_000


@dataclass(frozen=True, slots=True)
class Price:
    """1トークンの額（100万分の1ドル）。100万トークンあたりのドルと同じ数になる。"""

    fresh: Fraction
    cached: Fraction
    output: Fraction

    @property
    def cache_write(self) -> Fraction:
        """5分だけ残す控えを作るときは、ふつうの入力の1.25倍かかる。"""
        return self.fresh * Fraction(5, 4)


# Claude API の公式の値段（2027-01-02 に見た。Haiku は10万トークンまでの額）。
# 控えを読む額の割合は、Haiku だけが違う。ここにないモデルは額が分からないので使えない
PRICES: Mapping[str, Price] = {
    MAIN_MODEL: Price(Fraction(4), Fraction(1, 5), Fraction(20)),
    LIGHT_MODEL: Price(Fraction(2), Fraction(1, 10), Fraction(10)),
    "claude-haiku-5-5": Price(Fraction(1, 10), Fraction(1, 100), Fraction(1, 2)),
}


@dataclass(frozen=True, slots=True)
class Tokens:
    """1回の呼び出しで使った量。"""

    fresh: int
    cache_write: int
    cached: int
    output: int


@dataclass(frozen=True, slots=True)
class Call:
    """残す記録。1回の呼び出しで1件。同じ entry_id で残し直すと、前の分と入れ替わる。"""

    entry_id: str
    # 何のための呼び出しか。例: 予想、予想の確かめ
    purpose: str
    model: str
    tokens: Tokens
    cost: int


def cost_of(model: str, tokens: Tokens) -> int:
    """1回の額。少なく数えないように、端数は切り上げる。"""
    price = PRICES[model]
    return ceil(
        tokens.fresh * price.fresh
        + tokens.cache_write * price.cache_write
        + tokens.cached * price.cached
        + tokens.output * price.output
    )


class Level(StrEnum):
    """額に応じた書き方。"""

    NORMAL = "normal"
    # 書き直しを1回までにする
    CAREFUL = "careful"
    # 軽いモデルで書く。書き直しも1回まで
    LIGHT = "light"
    STOPPED = "stopped"


@dataclass(frozen=True, slots=True)
class Limits:
    """線の額。careful は、周期の半分の日までに届いたときだけ効く。"""

    stop: int
    light: int | None = None
    careful: int | None = None


LIMITS: Mapping[Place, Limits] = {
    Place.PRODUCTION: Limits(stop=90 * DOLLAR, light=80 * DOLLAR, careful=50 * DOLLAR),
    Place.STAGING: Limits(stop=10 * DOLLAR),
}


@dataclass(frozen=True, slots=True)
class Spent:
    """今の周期に使った額。"""

    total: int = 0
    # そのうち、周期の半分の日までに使った額
    first_half: int = 0


def level_of(spent: Spent, limits: Limits) -> Level:
    """線にちょうど届いたら、超えたとみなす。"""
    if spent.total >= limits.stop:
        return Level.STOPPED
    if limits.light is not None and spent.total >= limits.light:
        return Level.LIGHT
    # 半分の日を過ぎても元に戻さない。使いすぎの勢いのまま月末を迎えないため
    if limits.careful is not None and spent.first_half >= limits.careful:
        return Level.CAREFUL
    return Level.NORMAL
