# 仕様: PRC-pick
"""AI が決めた勝敗とスコアが、動かしてよい範囲に収まっているかを確かめる。"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum

from yakiu.domain.estimate import Material
from yakiu.domain.game import Side
from yakiu.domain.odds import BIG_MARGIN, Chance
from yakiu.domain.scoring import Score

# 勝つ確率の差がこれより小さい試合だけ、計算と逆にしてよい。ちょうどなら逆にしない
REVERSE_BELOW = 10
# 逆にするのに要る、同じチームに有利な材料の数
REVERSE_MATERIALS = 2
# 逆にする理由に使ってよい材料
REVERSIBLE = frozenset({Material.MATCHUP, Material.FORM, Material.BULLPEN, Material.JINX})
MANY_RUNS = 10


class Swing(StrEnum):
    """スコアを振る先。"""

    SHUTOUT = "shutout"
    MANY_RUNS = "many_runs"
    BIG_MARGIN = "big_margin"


# 実際の試合の割合
SWING_RATES: Mapping[Swing, float] = {
    Swing.SHUTOUT: 0.20,
    Swing.MANY_RUNS: 0.085,
    Swing.BIG_MARGIN: 0.33,
}


class Basis(StrEnum):
    """振る根拠。"""

    ATTACK = "attack"
    OPPONENT_DEFENCE = "opponent_defence"
    STARTER = "starter"
    # 直近の打線の調子。これだけでは振らない
    RECENT_ATTACK = "recent_attack"


SOLID = frozenset({Basis.ATTACK, Basis.OPPONENT_DEFENCE, Basis.STARTER})


@dataclass(frozen=True, slots=True)
class Pick:
    """AI が決めた予想。"""

    score: Score
    # 計算と違う予想にした理由。振ったときは、なぜ振ったか
    reason: str = ""
    # 計算と逆にするのに使った材料
    used: frozenset[Material] = frozenset()
    # 振る根拠
    basis: frozenset[Basis] = frozenset()


def swings_of(score: Score) -> frozenset[Swing]:
    """そのスコアが、どの振り方に当たるか。"""
    found = {
        Swing.SHUTOUT: min(score.home, score.visitor) == 0,
        Swing.MANY_RUNS: max(score.home, score.visitor) >= MANY_RUNS,
        Swing.BIG_MARGIN: score.margin >= BIG_MARGIN,
    }
    return frozenset(swing for swing, hit in found.items() if hit)


def swing_guide(games: int) -> Mapping[Swing, float]:
    """その日の試合の数での目安。上限でも義務でもない。"""
    return {swing: rate * games for swing, rate in SWING_RATES.items()}


def may_reverse(chance: Chance) -> bool:
    """計算と逆の勝敗か、引き分けにしてよい試合か。画面に出す%で比べる。"""
    return chance.gap < REVERSE_BELOW


def is_reversed(score: Score, chance: Chance) -> bool:
    """計算で負けると出たほうの勝ちにしたか。引き分けの予想は、材料2つが要る「逆」には数えない。"""
    return None not in (score.winner, chance.favorite) and score.winner is not chance.favorite


def differs(score: Score, chance: Chance) -> bool:
    """計算と違う勝敗か。勝つ確率が同じ試合は、計算が決めていないので、どれを選んでも違わない。"""
    return chance.favorite is not None and score.winner is not chance.favorite


def pick_problems(pick: Pick, chance: Chance, edges: Mapping[Material, Side]) -> tuple[str, ...]:
    """決まりに合わない所。edges は、プログラムが出した、材料ごとの有利なチーム。"""
    return tuple(_problems(pick, chance, edges))


def _problems(pick: Pick, chance: Chance, edges: Mapping[Material, Side]) -> Iterator[str]:
    swings = swings_of(pick.score)
    if pick.score.winner is None and not may_reverse(chance):
        yield f"勝つ確率の差が{chance.gap}ポイントあるので、引き分けにできない"
    if is_reversed(pick.score, chance):
        if not may_reverse(chance):
            yield f"勝つ確率の差が{chance.gap}ポイントあるので、計算と逆にできない"
        # 使った材料はページに書くので、予想と合わない材料が混ざっていても止める
        good = {x for x in pick.used & REVERSIBLE if edges.get(x) is pick.score.winner}
        if len(good) < REVERSE_MATERIALS or good != pick.used:
            yield f"逆にするには、勝つと予想したチームに有利な材料が{REVERSE_MATERIALS}つ以上要る"
    if differs(pick.score, chance) and not pick.reason.strip():
        yield "計算と違う勝敗にした理由がない"
    if swings and not pick.reason.strip():
        yield "スコアを振った理由がない"
    if swings and not pick.basis & SOLID:
        yield "スコアを振る根拠に、シーズンを通した打線の力、相手の守り、先発の力のどれもない"
