# 仕様: PRC-estimate
"""材料を「何点ぶん有利か」に直し、両チームの得点の見込みを出す。"""

from dataclasses import dataclass
from enum import StrEnum

from yakiu.domain.game import REGULATION, Side

# 先発の投球回がこれに足りないぶんは、リーグ平均とみなす
FULL_INNINGS = 100
# 選手1人の1試合あたりの WAR の差を、得点に直すときに掛ける
RUNS_PER_WAR = 10
# ホームのチームに足す得点
HOME_RUNS = 0.2
# 先発の力の、リーグ平均
AVERAGE_INDEX = 100.0


class Material(StrEnum):
    """8つの見るところ。"""

    TEAM = "team"
    STARTER = "starter"
    PARK = "park"
    ABSENCE = "absence"
    MATCHUP = "matchup"
    FORM = "form"
    BULLPEN = "bullpen"
    JINX = "jinx"


@dataclass(frozen=True, slots=True)
class Weights:
    """点数への重み。1 なら、平均との差を全部信じる。"""

    team: float = 0.5
    starter: float = 0.5
    park: float = 0.25
    absence: float = 0.5


# 仕様書の重み。ほかの重みは、年1回の確かめでだけ使う
SPEC_WEIGHTS = Weights()
# 両チームの差の上限（点）
ATTACK_LIMIT = 0.8
DEFENCE_LIMIT = 0.2
STARTER_LIMIT = 0.5
ABSENCE_LIMIT = 0.3


@dataclass(frozen=True, slots=True)
class Sample:
    """投手の1シーズンの数字と、投球回。

    先発の力は FIP- の読み方で、100 がリーグ平均、小さいほどよい。
    """

    value: float
    innings: float


@dataclass(frozen=True, slots=True)
class TeamSheet:
    """片方のチームの材料。"""

    # 1試合の平均得点と平均失点から、リーグ平均を引いた数
    attack: float
    defence: float
    # 100回に足りないぶんを埋めたあとの、先発の力
    starter_index: float
    # 先発が投げる見込みの回
    starter_innings: float
    # 代わりに出る選手から休む選手を引いた、1試合あたりの WAR の合計
    absence: float = 0.0


@dataclass(frozen=True, slots=True)
class Part:
    """1つの材料が、両チームの得点を何点動かしたか。"""

    material: Material
    home: float
    visitor: float


@dataclass(frozen=True, slots=True)
class Estimate:
    """得点の見込み。base に parts を全部足すと、home と visitor になる。"""

    base: float
    parts: tuple[Part, ...]

    @property
    def home(self) -> float:
        return self.base + sum(part.home for part in self.parts)

    @property
    def visitor(self) -> float:
        return self.base + sum(part.visitor for part in self.parts)


@dataclass(frozen=True, slots=True)
class Filled:
    """100回に足りないぶんを埋めた数字。"""

    value: float
    # 昨季の数字を混ぜたか。「昨季を含む」と出すかを決める
    uses_last: bool


def fill(average: float, this: Sample | None, last: Sample | None) -> Filled:
    """今季、昨季の順に合わせて100回まで使い、残りはリーグ平均で埋める。"""
    total = 0.0
    left = float(FULL_INNINGS)
    used_last = 0.0
    if this:
        used = min(this.innings, left)
        total += this.value * used
        left -= used
    if last:
        used_last = min(last.innings, left)
        total += last.value * used_last
        left -= used_last
    return Filled((total + average * left) / FULL_INNINGS, used_last > 0)


def limited(home: float, visitor: float, limit: float) -> tuple[float, float]:
    """両チームの差を上限までにする。2つの合計は変えない。"""
    excess = abs(home - visitor) - limit
    if excess <= 0:
        return home, visitor
    shift = excess / 2 if home > visitor else -excess / 2
    return home - shift, visitor + shift


def estimate(
    base: float,
    home: TeamSheet,
    visitor: TeamSheet,
    park: float,
    weights: Weights = SPEC_WEIGHTS,
) -> Estimate:
    """リーグの平均得点 base に、4つの材料を足し引きする。

    park は球場の点の入りやすさで、1 が平均。
    """
    attack = limited(home.attack * weights.team, visitor.attack * weights.team, ATTACK_LIMIT)
    # 相手の失点の多さは、自分の得点に足す
    defence = limited(
        visitor.defence * weights.team * _relief_share(visitor),
        home.defence * weights.team * _relief_share(home),
        DEFENCE_LIMIT,
    )
    starter = limited(
        _off_starter(base, visitor) * weights.starter,
        _off_starter(base, home) * weights.starter,
        STARTER_LIMIT,
    )
    absence = limited(
        home.absence * RUNS_PER_WAR * weights.absence,
        visitor.absence * RUNS_PER_WAR * weights.absence,
        ABSENCE_LIMIT,
    )
    before = [base + attack[i] + defence[i] + starter[i] + absence[i] for i in range(len(Side))]
    # 点の入りやすさは両チームに同じように掛け、ホームの0.2点はそのあとに足す
    more = (park - 1) * weights.park
    return Estimate(
        base,
        (
            Part(Material.TEAM, attack[0] + defence[0], attack[1] + defence[1]),
            Part(Material.STARTER, *starter),
            Part(Material.PARK, before[0] * more + HOME_RUNS, before[1] * more),
            Part(Material.ABSENCE, *absence),
        ),
    )


def _relief_share(team: TeamSheet) -> float:
    """先発が降りたあとの回の割合。"""
    return 1 - min(team.starter_innings, REGULATION) / REGULATION


def _off_starter(base: float, team: TeamSheet) -> float:
    """その先発が投げている間に、相手が平均より何点多く取るか。"""
    better = team.starter_index / AVERAGE_INDEX - 1
    return base * better * min(team.starter_innings, REGULATION) / REGULATION
