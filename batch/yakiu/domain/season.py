# 仕様: PRC-estimate, PRC-dh, PRC-standings
"""シーズンの記録から、チームと投手の成績を集める。"""

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Self

from yakiu.domain.game import OUTS_PER_INNING, Competition, GameRecord
from yakiu.domain.scoring import score_of

# 成績と順位表に数える試合。クライマックスシリーズと日本シリーズは入れない（PRC-standings）
COUNTED = (Competition.REGULAR, Competition.INTERLEAGUE)
# 今季の試合がこの数に届くまで、足りないぶんを昨季の成績で埋める（PRC-estimate）。
# 重みを決めた試し（決定記録 0002）は、今季の記録だけを使い、
# 1チーム30試合ほどたった5月1日から始めている
FILL_GAMES = 30

# 1試合の得点に掛ける数。昨季の、指名打者のない試合を直すときに使う（PRC-dh）
type Scale = Callable[[GameRecord], float]


def unscaled(_: GameRecord) -> float:
    return 1.0


@dataclass(frozen=True, slots=True)
class Totals:
    """1チームの得点の合計。"""

    games: float = 0
    scored: float = 0
    allowed: float = 0
    # 自分の球場と、それ以外での、両チームの得点の合計
    home_games: float = 0
    home_runs: float = 0
    away_runs: float = 0
    # 投手全員が取ったアウトと、そのうち先発が取ったアウト
    outs: float = 0
    start_outs: float = 0

    def plus(self, other: Self, times: float = 1) -> "Totals":
        return Totals(
            games=self.games + other.games * times,
            scored=self.scored + other.scored * times,
            allowed=self.allowed + other.allowed * times,
            home_games=self.home_games + other.home_games * times,
            home_runs=self.home_runs + other.home_runs * times,
            away_runs=self.away_runs + other.away_runs * times,
            outs=self.outs + other.outs * times,
            start_outs=self.start_outs + other.start_outs * times,
        )

    def share_of(self, last: "Totals") -> float:
        """昨季の成績を混ぜる割合。今季の試合が足りているか、昨季の記録がなければ0。"""
        return max(0.0, FILL_GAMES - self.games) / last.games if last.games else 0.0

    def filled(self, last: "Totals") -> "Totals":
        """今季の試合が足りないぶんだけ、昨季の成績を混ぜる。"""
        return self.plus(last, self.share_of(last))

    @property
    def park(self) -> float:
        """自分の球場の点の入りやすさ。1 が、ほかの球場と同じ。比べられないときも 1。"""
        away_games = self.games - self.home_games
        if not self.home_games or not away_games or not self.away_runs:
            return 1.0
        return (self.home_runs / self.home_games) / (self.away_runs / away_games)


@dataclass(frozen=True, slots=True)
class Pitching:
    """1人の投手の成績。"""

    outs: int = 0
    runs: float = 0
    starts: int = 0
    start_outs: int = 0

    def plus(self, other: Self) -> "Pitching":
        return Pitching(
            self.outs + other.outs,
            self.runs + other.runs,
            self.starts + other.starts,
            self.start_outs + other.start_outs,
        )

    @property
    def innings(self) -> float:
        return self.outs / OUTS_PER_INNING


@dataclass(frozen=True, slots=True)
class Season:
    """1シーズンぶんの成績。"""

    teams: Mapping[str, Totals]
    pitchers: Mapping[str, Pitching]


NO_SEASON = Season({}, {})


def season_of(games: Iterable[GameRecord], scale: Scale = unscaled) -> Season:
    """成立した公式戦から集める。"""
    teams: defaultdict[str, Totals] = defaultdict(Totals)
    pitchers: defaultdict[str, Pitching] = defaultdict(Pitching)
    for game in games:
        score = score_of(game)
        if score is None or game.competition not in COUNTED:
            continue
        times = scale(game)
        home, visitor = score.home * times, score.visitor * times
        both = home + visitor
        teams[game.key.home] = teams[game.key.home].plus(
            Totals(1, home, visitor, home_games=1, home_runs=both)
        )
        teams[game.key.visitor] = teams[game.key.visitor].plus(
            Totals(1, visitor, home, away_runs=both)
        )
        for line in game.pitching:
            started = line.line_no == 1
            team = game.key.team_of(line.side)
            teams[team] = teams[team].plus(Totals(outs=line.outs, start_outs=line.outs * started))
            pitchers[line.player_id] = pitchers[line.player_id].plus(
                Pitching(line.outs, line.runs * times, int(started), line.outs * started)
            )
    return Season(dict(teams), dict(pitchers))
