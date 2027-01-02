# 設計: DAT-games, DAT-batting, DAT-plays, DAT-pitching, DAT-starters, DAT-moves, DAT-absences
"""試合の記録の形。取得元の書き方にも、データベースにもよらない。"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum

from yakiu.domain.notes import Link


class Side(StrEnum):
    """どちらのチームか。"""

    VISITOR = "visitor"
    HOME = "home"

    @property
    def other(self) -> "Side":
        return Side.HOME if self is Side.VISITOR else Side.VISITOR


def leader(home: float, visitor: float) -> Side | None:
    """数の大きいほう。同じなら空。"""
    if home == visitor:
        return None
    return Side.HOME if home > visitor else Side.VISITOR


class Competition(StrEnum):
    """試合の種類。オールスターとオープン戦は取り込まない。"""

    REGULAR = "regular"
    INTERLEAGUE = "interleague"
    CLIMAX = "climax"
    JAPAN_SERIES = "japan_series"


class Status(StrEnum):
    """試合がどう終わったか。"""

    SCHEDULED = "scheduled"
    FINAL = "final"
    CALLED = "called"
    CANCELLED = "cancelled"
    NO_GAME = "no_game"
    SUSPENDED = "suspended"

    @property
    def has_result(self) -> bool:
        """採点と集計に使える、成立した試合か。"""
        return self in PLAYED

    @property
    def settled(self) -> bool:
        """もう取りに行かなくてよいか。"""
        return self not in OPEN


# 成立した試合と、まだ取り終えていない試合
PLAYED = (Status.FINAL, Status.CALLED)
OPEN = (Status.SCHEDULED, Status.SUSPENDED)
# 1つの回のアウトの数
OUTS_PER_INNING = 3
# 延長に入る前までの回の数
REGULATION = 9


class Kind(StrEnum):
    """打席の結果。"""

    SINGLE = "single"
    DOUBLE = "double"
    TRIPLE = "triple"
    HOME_RUN = "home_run"
    GROUND_OUT = "ground_out"
    FLY_OUT = "fly_out"
    LINE_OUT = "line_out"
    DOUBLE_PLAY = "double_play"
    STRIKEOUT = "strikeout"
    ERROR = "error"
    FIELDERS_CHOICE = "fielders_choice"
    SAC_BUNT = "sac_bunt"
    SAC_BUNT_ERROR = "sac_bunt_error"
    SAC_BUNT_CHOICE = "sac_bunt_choice"
    SAC_FLY = "sac_fly"
    WALK = "walk"
    INTENTIONAL_WALK = "intentional_walk"
    HIT_BY_PITCH = "hit_by_pitch"


HITS = frozenset({Kind.SINGLE, Kind.DOUBLE, Kind.TRIPLE, Kind.HOME_RUN})
WALKS = frozenset({Kind.WALK, Kind.INTENTIONAL_WALK})
# 打数に数えない結果
NOT_AT_BAT = WALKS | {
    Kind.HIT_BY_PITCH,
    Kind.SAC_BUNT,
    Kind.SAC_BUNT_ERROR,
    Kind.SAC_BUNT_CHOICE,
    Kind.SAC_FLY,
}


class Decision(StrEnum):
    """投手に付いた印。"""

    NONE = ""
    WIN = "win"
    LOSS = "loss"
    SAVE = "save"
    HOLD = "hold"


@dataclass(frozen=True, slots=True)
class GameKey:
    """1つの試合を指すもの。中止のあとの振替は、同じ回戦でも日付が違うので別の試合になる。"""

    game_date: date
    home: str
    visitor: str
    round_no: int

    @property
    def game_id(self) -> str:
        return f"{self.game_date.isoformat()}-{self.home}-{self.visitor}-{self.round_no:02}"

    def team_of(self, side: Side) -> str:
        return self.home if side is Side.HOME else self.visitor

    def side_of(self, team: str) -> Side | None:
        """そのチームがどちら側か。出ていない試合は空。"""
        return next((side for side in Side if self.team_of(side) == team), None)


@dataclass(frozen=True, slots=True)
class ScheduledGame:
    """日程の1行。"""

    key: GameKey
    place: str
    start_time: str
    # 知らない書き方の状態は空。1試合のために、ほかの試合まで止めない
    status: Status | None
    # 途中の得点が入ることがあるので、終わったかどうかはここから決めない
    home_runs: int | None = None
    visitor_runs: int | None = None
    # 責任投手の短い名前。試合の前と引き分けは空
    winner: str = ""
    loser: str = ""


@dataclass(frozen=True, slots=True)
class InningRuns:
    """1つの回の得点。"""

    side: Side
    inning: int
    runs: int


@dataclass(frozen=True, slots=True)
class BattingLine:
    """打撃成績の1行。途中から出た選手も1行ずつ持つ。"""

    side: Side
    line_no: int
    slot: int
    player_id: str
    name: str
    # 取得元の書き方のまま。かっこの中が、先発したときの守備位置
    positions: str
    at_bats: int
    runs: int
    hits: int
    rbi: int
    steals: int

    @property
    def started(self) -> bool:
        return self.positions.startswith("(")


@dataclass(frozen=True, slots=True)
class PlateAppearance:
    """打席1つ。"""

    side: Side
    seq: int
    inning: int
    slot: int
    batter_id: str
    pitcher_id: str
    kind: Kind
    direction: str
    rbi: int


@dataclass(frozen=True, slots=True)
class PitchingLine:
    """投手成績の1行。並びは投げた順。"""

    side: Side
    line_no: int
    player_id: str
    name: str
    decision: Decision
    pitches: int
    batters: int
    outs: int
    hits: int
    home_runs: int
    walks: int
    hit_by_pitch: int
    strikeouts: int
    wild_pitches: int
    balks: int
    runs: int
    earned_runs: int


def last_year(day: date) -> int:
    """day の試合から見た、すぐ前の年。"""
    return day.year - 1


@dataclass(frozen=True, slots=True)
class Outing:
    """前の年の、投手が投げた1試合。"""

    season: int
    opponent: str
    line: PitchingLine


@dataclass(frozen=True, slots=True)
class Starter:
    """1つの試合の、片方のチームの先発。"""

    game_id: str
    side: Side
    name: str
    # 予告先発のページに選手の番号がないときは空
    player_id: str | None = None


@dataclass(frozen=True, slots=True)
class GameRecord:
    """1試合ぶんの記録。成立しなかった試合は、選手の成績を持たない。"""

    key: GameKey
    competition: Competition
    place: str
    status: Status
    # 終わった日。成立した試合だけが持つ。続きをやった試合では、取り込んだ日
    ended_on: date | None = None
    home_runs: int | None = None
    visitor_runs: int | None = None
    # 責任投手の短い名前。試合の前と引き分けは空
    winner: str = ""
    loser: str = ""
    innings: tuple[InningRuns, ...] = ()
    batting: tuple[BattingLine, ...] = ()
    plays: tuple[PlateAppearance, ...] = ()
    pitching: tuple[PitchingLine, ...] = ()

    @property
    def last_day(self) -> date:
        """終わった日。まだ終わっていないか、成立しなかった試合は、予定の日。"""
        return self.ended_on or self.key.game_date

    def runs_of(self, side: Side) -> int | None:
        return self.home_runs if side is Side.HOME else self.visitor_runs

    def starters(self) -> tuple[Starter, ...]:
        """実際に先発した投手。投手成績の1人目。"""
        return tuple(
            Starter(self.key.game_id, line.side, line.name, line.player_id)
            for side in Side
            for line in self.pitching
            if line.side is side and line.line_no == 1
        )

    def starter_ids(self) -> Mapping[Side, str]:
        """実際に先発した投手の番号。"""
        return {line.side: line.player_id for line in self.pitching if line.line_no == 1}


class MoveKind(StrEnum):
    """公示の種類。"""

    REGISTERED = "registered"
    REMOVED = "removed"


@dataclass(frozen=True, slots=True)
class RosterMove:
    """出場選手の登録か抹消の1件。"""

    move_date: date
    team: str
    kind: MoveKind
    player_id: str
    name: str
    position: str
    # 報道で分かった、抜けた理由。まだ分からないか、登録なら空
    reason: str = ""
    # reason の出典
    links: tuple[Link, ...] = ()


@dataclass(frozen=True, slots=True)
class DayPlan:
    """その日の朝に分かっている、これからの試合。結果は入れない。"""

    key: GameKey
    place: str
    starters: tuple[Starter, ...] = field(default=())
