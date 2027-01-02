# 仕様: PRC-dh, PRC-lineup
"""指名打者のなかった昨季のセ・リーグの試合を、指名打者のある得点に直す。"""

from collections import Counter
from collections.abc import Iterable, Mapping

from yakiu.domain.game import HITS, NOT_AT_BAT, WALKS, GameKey, GameRecord, Kind
from yakiu.domain.pairing import SLOTS
from yakiu.domain.season import COUNTED, Scale
from yakiu.domain.teams import League

# セ・リーグに指名打者がある最初の年
DH_FROM = 2027

# 打席の結果1つの、得点の値打ち。Pete Palmer の Batting Runs の係数。
# アウトの値は固定せず、平均的な打者の合計が0になるように、その年の記録から決める
RUN_VALUES: Mapping[Kind, float] = {
    Kind.SINGLE: 0.47,
    Kind.DOUBLE: 0.78,
    Kind.TRIPLE: 1.09,
    Kind.HOME_RUN: 1.40,
    Kind.WALK: 0.33,
    Kind.INTENTIONAL_WALK: 0.33,
    Kind.HIT_BY_PITCH: 0.33,
}
# 犠打と犠飛は、この係数の元の式で数えないので、ここでも数えない
COUNTED_KINDS = frozenset(Kind) - (NOT_AT_BAT - WALKS - {Kind.HIT_BY_PITCH})
OUTS = COUNTED_KINDS - HITS - WALKS - {Kind.HIT_BY_PITCH}


def _gained(kinds: Counter[Kind]) -> float:
    return sum(RUN_VALUES.get(kind, 0) * count for kind, count in kinds.items())


def _outs(kinds: Counter[Kind]) -> int:
    return sum(kinds[kind] for kind in OUTS)


def has_dh(league: League, year: int) -> bool:
    """その年の、そのリーグの球場の試合に、指名打者があるか。"""
    return league is not League.CENTRAL or year >= DH_FROM


def is_without_dh(key: GameKey, leagues: Mapping[str, League]) -> bool:
    """指名打者のない試合か。2026年までの、セ・リーグの球団がホームの試合。"""
    return not has_dh(leagues[key.home], key.game_date.year)


def fielders_of(key: GameKey, leagues: Mapping[str, League]) -> int:
    """1チームのスタメンのうち、投手を除いた人数。"""
    return SLOTS - is_without_dh(key, leagues)


def dh_uplift(games: Iterable[GameRecord], leagues: Mapping[str, League]) -> float:
    """得点に掛ける数。9番に入った投手の打席を、同じ試合のほかの打者の平均に置きかえて決める。

    直す試合がなければ 1。
    """
    pitchers: Counter[Kind] = Counter()
    hitters: Counter[Kind] = Counter()
    runs = 0
    for game in games:
        if game.competition not in COUNTED or not is_without_dh(game.key, leagues):
            continue
        runs += (game.home_runs or 0) + (game.visitor_runs or 0)
        who = {(line.side, line.player_id) for line in game.pitching}
        for play in game.plays:
            if play.kind in COUNTED_KINDS:
                pitching = play.slot == SLOTS and (play.side, play.batter_id) in who
                (pitchers if pitching else hitters)[play.kind] += 1
    if not runs or not _outs(hitters):
        return 1.0
    out_value = -_gained(hitters) / _outs(hitters)
    # 平均的な打者は0なので、投手の合計が、そのまま足りなかった得点になる
    lost = -(_gained(pitchers) + out_value * _outs(pitchers))
    return 1 + lost / runs


def dh_scale(uplift: float, leagues: Mapping[str, League]) -> Scale:
    """昨季の得点、失点、球場の点の入りやすさを、同じ割合だけ上げる。"""
    return lambda game: uplift if is_without_dh(game.key, leagues) else 1.0
