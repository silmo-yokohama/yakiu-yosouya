# 仕様: PRC-lineup
"""スタメンの野手を、公開の時刻までに分かっている記録だけで予測する。"""

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass

from yakiu.domain.game import BattingLine, GameRecord, MoveKind, RosterMove
from yakiu.domain.pairing import SLOTS

# 先発した回数を数える、直近の試合の数
RECENT_GAMES = 3
# その投手のとき以外の試合で先発した割合がこれより低い選手を「その投手のときだけ出る選手」とみなす。
# 半分も先発していなければ、ふだんの先発ではないと見る。昨季の記録で確かめるまでの仮の値
ONLY_THEN_RATE = 0.5
CATCHER = "捕"
PITCHER = "投"


@dataclass(frozen=True, slots=True)
class Matchup:
    """予測するチームと、両チームの先発投手の番号。"""

    team: str
    own_starter: str
    other_starter: str


@dataclass(frozen=True, slots=True)
class Batter:
    """予測したスタメンの1人。"""

    player_id: str
    name: str
    # 前の試合を途中で退いた選手。「出場は微妙」と付ける
    doubtful: bool


@dataclass(frozen=True, slots=True)
class _Game:
    """1つのチームから見た、前の試合。"""

    lines: tuple[BattingLine, ...]
    own_starter: str
    other_starter: str

    @property
    def starters(self) -> tuple[BattingLine, ...]:
        """先発した野手。打席に立った投手は入れない。"""
        return tuple(x for x in self.lines if x.started and _position(x) != PITCHER)


def _position(line: BattingLine) -> str:
    """先発したときの守備位置。「(二)遊」なら二。"""
    return line.positions.removeprefix("(")[:1]


def _games_of(team: str, past: Iterable[GameRecord]) -> list[_Game]:
    """そのチームの試合を、新しい順に。"""
    found = []
    for game in sorted(past, key=lambda x: (x.key.game_date, x.key.round_no), reverse=True):
        side = game.key.side_of(team)
        if side is None or not game.status.has_result:
            continue
        starters = game.starter_ids()
        found.append(
            _Game(
                tuple(x for x in game.batting if x.side is side),
                starters.get(side, ""),
                starters.get(side.other, ""),
            )
        )
    return found


def removed_players(moves: Iterable[RosterMove]) -> frozenset[str]:
    """抹消されたままの選手。そのあと登録し直された選手は入れない。"""
    return frozenset(x.player_id for x in still_out(moves))


def still_out(moves: Iterable[RosterMove]) -> tuple[RosterMove, ...]:
    """抜けたままの選手の、最後の抹消。"""
    last = {x.player_id: x for x in sorted(moves, key=lambda x: x.move_date)}
    return tuple(x for x in last.values() if x.kind is MoveKind.REMOVED)


def _started(games: Iterable[_Game], player: str) -> int:
    return sum(any(x.player_id == player for x in game.starters) for game in games)


def _only_then(games: Sequence[_Game], opponent: str) -> list[BattingLine]:
    """今日の相手先発と当たった試合には全部先発し、ほかの試合ではあまり先発しない選手。"""
    then = [game for game in games if game.other_starter == opponent]
    rest = [game for game in games if game.other_starter != opponent]
    if not then or not rest:
        return []
    return [
        line
        for line in then[0].starters
        if _started(then, line.player_id) == len(then)
        and _started(rest, line.player_id) < len(rest) * ONLY_THEN_RATE
    ]


def _catcher(games: Sequence[_Game], own_starter: str, out: Collection[str]) -> str | None:
    """その日の先発投手と組んだ回数が多い捕手。同じ回数なら、新しい試合で組んだ捕手。"""
    pairs: dict[str, int] = {}
    for game in games:
        if game.own_starter == own_starter:
            for line in game.starters:
                if _position(line) == CATCHER and line.player_id not in out:
                    pairs[line.player_id] = pairs.get(line.player_id, 0) + 1
    # 新しい試合から数えているので、同じ回数なら先に入れたほうが新しい
    return max(pairs, key=lambda player: pairs[player]) if pairs else None


def _left_early(game: _Game, player: str) -> bool:
    """先発したあと、同じ打順にほかの選手が入ったか。"""
    return any(
        line.player_id == player
        and line.started
        and any(x.slot == line.slot and x.line_no > line.line_no for x in game.lines)
        for line in game.lines
    )


def predict_lineup(
    matchup: Matchup,
    past: Iterable[GameRecord],
    *,
    moves: Iterable[RosterMove] = (),
    size: int = SLOTS,
) -> tuple[Batter, ...]:
    """野手を size 人選び、いつもの打順の順に並べる。前の試合がなければ空。

    size を変えるのは、指名打者のなかった昨季の試合で試すときだけ。
    """
    games = _games_of(matchup.team, past)
    if not games:
        return ()
    out = removed_players(moves)
    latest: dict[str, tuple[int, BattingLine]] = {}
    for age, game in enumerate(games):
        for line in game.starters:
            latest.setdefault(line.player_id, (age, line))
    # 直近3試合で先発した回数、新しさ、打順の順。3試合で足りなければ、その前に先発した選手が続く
    ranking = sorted(
        (player for player in latest if player not in out),
        key=lambda x: (-_started(games[:RECENT_GAMES], x), latest[x][0], latest[x][1].slot),
    )
    first = [
        x.player_id for x in _only_then(games, matchup.other_starter) if x.player_id not in out
    ]
    catcher = _catcher(games, matchup.own_starter, out) or next(
        (x for x in ranking if _position(latest[x][1]) == CATCHER), None
    )
    if catcher:
        # マスクをかぶるのは1人なので、ほかの捕手は、捕手として選ばない
        first = [x for x in first if _position(latest[x][1]) != CATCHER]
        ranking = [x for x in ranking if _position(latest[x][1]) != CATCHER]
        first.insert(0, catcher)
    picked = list(dict.fromkeys([*first, *_fill(ranking, first, latest)]))[:size]
    picked.sort(key=lambda x: (latest[x][1].slot, latest[x][0]))
    return tuple(Batter(x, latest[x][1].name, _left_early(games[0], x)) for x in picked)


def _fill(
    ranking: Sequence[str], first: Sequence[str], latest: dict[str, tuple[int, BattingLine]]
) -> list[str]:
    """先に決めた選手と守備位置が重なる選手を後ろへ回す。代わりに外れるのは、同じ位置の選手のため。"""
    taken = {_position(latest[x][1]) for x in first}
    rest = [x for x in ranking if x not in first]
    return sorted(rest, key=lambda x: _position(latest[x][1]) in taken)
