# 仕様: PRC-preseason
# 設計: ARC-layers
"""開幕前の順位予想の、選手の計算。出入り、年齢、DH を、何勝ぶんかに直す。"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date

# 翌年の WAR の見込み。前の年と、その前の年に掛ける数（PRC-preseason）
BATTER_WEIGHTS = (0.43, 0.39)
PITCHER_WEIGHTS = (0.34, 0.23)
# 来日1年目の WAR（PRC-preseason）
NEWCOMER_BATTER = 1.0
NEWCOMER_PITCHER = 0.6
# 来日1年目の打者の、打つ分と守る分。足すと NEWCOMER_BATTER になる（PRC-preseason）
NEWCOMER_OFFENSE = 1.3
NEWCOMER_DEFENSE = -0.3
# 年齢で足し引きする勝ち数（PRC-preseason）
YOUNG_UNTIL = 24
DECLINE_FROM = 31
OLD_FROM = 34
YOUNG = 0.4
BATTER_DECLINE = -0.3
BATTER_OLD = -0.6
PITCHER_OLD = -0.25
# 年齢を数える主力の線。前の年にこれだけ出た選手（PRC-preseason）
REGULAR_APPEARANCES = 100
REGULAR_INNINGS = 20.0

# 前の年にいた所として書く、12球団の外（海外、独立リーグなど）
OUTSIDE = "outside"

FIELD = ("C", "1B", "2B", "3B", "SS", "LF", "CF", "RF")


@dataclass(frozen=True, slots=True)
class SeasonWar:
    """1人の1年ぶん。途中で移った選手は、全部の球団を足したもの。"""

    # 打撃と走塁の WAR、守備の WAR、投球の WAR
    offense: float
    defense: float
    pitching: float
    appearances: int
    innings: float
    # 守った位置
    positions: frozenset[str]

    @property
    def total(self) -> float:
        return self.offense + self.defense + self.pitching


@dataclass(frozen=True, slots=True)
class Player:
    """翌年の支配下の選手、または、いなくなった選手。team が空なら、12球団にいない。"""

    player_id: str
    pitcher: bool
    born: date | None
    last_team: str | None
    next_team: str | None
    last: SeasonWar | None
    before: SeasonWar | None
    # 来日1年目。ドラフトの新人は False のままにし、見込みを0にする
    newcomer: bool = False
    # 守れる位置。前の年の記録がない、来日1年目の選手だけに要る
    positions: frozenset[str] = frozenset()
    # 翌年に出られる割合。けがで半年休むなら 0.5
    available: float = 1.0

    def __post_init__(self) -> None:
        if not 0 <= self.available <= 1:
            message = f"{self.player_id} の出られる割合が0から1の外"
            raise ValueError(message)


def combined_season(seasons: Sequence[SeasonWar]) -> SeasonWar | None:
    """途中で移った選手の、球団ごとの記録を足す。記録がなければ空。"""
    if not seasons:
        return None
    return SeasonWar(
        offense=sum(each.offense for each in seasons),
        defense=sum(each.defense for each in seasons),
        pitching=sum(each.pitching for each in seasons),
        appearances=sum(each.appearances for each in seasons),
        innings=sum(each.innings for each in seasons),
        positions=frozenset().union(*(each.positions for each in seasons)),
    )


def last_team_of(
    given: str | None, next_team: str | None, *, last: Collection[str], before: Collection[str]
) -> str | None:
    """前の年の最後の球団。last と before は、前の年と一昨年に、一軍の記録がある球団。

    given は、人が確かめて書いた球団。記録からも決まらなければ、書いてもらうために止める。
    """
    if given is not None:
        if last and given not in last:
            message = "前の年の球団が、BASEMENT の記録と違う"
            raise ValueError(message)
        return None if given == OUTSIDE else given
    if len(last) == 1:
        return next(iter(last))
    # 途中で移った選手は、どちらが最後か分からない。一軍の記録がない年は、どこにいたか分からない。
    # どちらも、翌年と同じ球団の記録があれば、そこにいたと見る
    known = last or before
    if not known:
        return None
    if next_team not in known:
        message = "前の年の最後の球団が要る"
        raise ValueError(message)
    return next_team


def _weights(*, pitcher: bool) -> tuple[float, float]:
    return PITCHER_WEIGHTS if pitcher else BATTER_WEIGHTS


def _blend(player: Player, last: float, before: float) -> float:
    first, second = _weights(pitcher=player.pitcher)
    return first * last + second * before


def projected_war(player: Player) -> float:
    """1年まるごと出られるときの、翌年の WAR の見込み。"""
    if player.newcomer:
        return NEWCOMER_PITCHER if player.pitcher else NEWCOMER_BATTER
    return _blend(
        player,
        player.last.total if player.last else 0.0,
        player.before.total if player.before else 0.0,
    )


def key_player_gain(player: Player, good_war: float) -> float:
    """キーマンが良い年を送ったときに、見込みより増える勝ち。"""
    return good_war - projected_war(player) * player.available


def moves_war(players: Sequence[Player], team: str) -> float:
    """入った選手から出た選手を引いた、翌年の WAR の見込み。けがで休む分は、出た分に数える。"""
    gained = 0.0
    for player in players:
        war = projected_war(player)
        if player.next_team == team:
            gained += war * player.available
        if player.last_team == team:
            gained -= war
    return gained


def age_on_june_30(born: date, year: int) -> int:
    """シーズンの真ん中の、6月30日の時点の年齢。"""
    return year - born.year - ((born.month, born.day) > (6, 30))


def age_points(age: int, *, pitcher: bool) -> float:
    """その年齢の選手が、前の年から何勝ぶん動くと見るか。"""
    if age <= YOUNG_UNTIL:
        return YOUNG
    if age >= OLD_FROM:
        return PITCHER_OLD if pitcher else BATTER_OLD
    if age >= DECLINE_FROM and not pitcher:
        return BATTER_DECLINE
    return 0.0


def is_regular(player: Player) -> bool:
    last = player.last
    if last is None:
        return False
    if player.pitcher:
        return last.innings >= REGULAR_INNINGS
    return last.appearances >= REGULAR_APPEARANCES


def age_war(players: Sequence[Player], team: str, year: int) -> float:
    """翌年の team にいる主力の、年齢で動く分の合計。"""
    total = 0.0
    for player in players:
        if player.next_team != team or not is_regular(player):
            continue
        if player.born is None:
            message = f"{player.player_id} の生まれた日がない"
            raise ValueError(message)
        total += age_points(age_on_june_30(player.born, year), pitcher=player.pitcher)
    return total


@dataclass(frozen=True, slots=True)
class _Hitter:
    offense: float
    defense: float
    spots: tuple[int, ...]


def _hitters(players: Sequence[Player], team: str) -> list[_Hitter]:
    found = []
    for player in players:
        if player.next_team != team or player.pitcher:
            continue
        last, before = player.last, player.before
        if player.newcomer:
            offense, defense, positions = NEWCOMER_OFFENSE, NEWCOMER_DEFENSE, player.positions
        elif last is None:
            continue
        else:
            offense = _blend(player, last.offense, before.offense if before else 0.0)
            defense = _blend(player, last.defense, before.defense if before else 0.0)
            positions = last.positions
        found.append(
            _Hitter(
                offense * player.available,
                defense * player.available,
                tuple(i for i, name in enumerate(FIELD) if name in positions),
            )
        )
    return found


def _best_lineups(hitters: Sequence[_Hitter]) -> Mapping[tuple[int, bool], float]:
    """埋まった守備の位置と、DH を使ったかごとの、いちばん大きい WAR の合計。"""
    best: dict[tuple[int, bool], float] = {(0, False): 0.0}
    for hitter in hitters:
        grown = dict(best)
        for (filled, used), total in best.items():
            options = [
                ((filled | 1 << spot, used), total + hitter.offense + hitter.defense)
                for spot in hitter.spots
                if not filled & 1 << spot
            ]
            if not used:
                options.append(((filled, True), total + hitter.offense))
            for key, value in options:
                if value > grown.get(key, float("-inf")):
                    grown[key] = value
        best = grown
    return best


def dh_gain(players: Sequence[Player], team: str) -> float:
    """DH がある時とない時の、いちばん強い並びの WAR の差。"""
    best = _best_lineups(_hitters(players, team))
    full = (1 << len(FIELD)) - 1
    if (full, True) not in best or (full, False) not in best:
        message = f"{team} の守備の位置が埋まらない"
        raise ValueError(message)
    return best[full, True] - best[full, False]
