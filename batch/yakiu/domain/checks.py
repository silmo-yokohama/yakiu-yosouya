# 仕様: PRC-morning, PRC-results, PRC-replay
# 設計: DAT-games
"""取った数字の検算。1つでも合わない試合は、残さない。"""

from collections.abc import Iterator

from yakiu.domain.game import (
    HITS,
    NOT_AT_BAT,
    OUTS_PER_INNING,
    WALKS,
    Decision,
    GameRecord,
    Kind,
    ScheduledGame,
    Side,
    Status,
)
from yakiu.domain.pairing import SLOTS


def _differ(what: str, left: object, right: object) -> Iterator[str]:
    if left != right:
        yield f"{what}が合わない（{left} と {right}）"


def _batting(game: GameRecord, side: Side) -> Iterator[str]:
    lines = [line for line in game.batting if line.side is side]
    plays = [play for play in game.plays if play.side is side]
    yield from _differ(f"{side}: 選手の得点の合計", sum(x.runs for x in lines), game.runs_of(side))
    yield from _differ(
        f"{side}: 先発した打者の人数", len({x.slot for x in lines if x.started}), SLOTS
    )
    for line in lines:
        mine = [
            play for play in plays if (play.slot, play.batter_id) == (line.slot, line.player_id)
        ]
        who = f"{side}: 打撃{line.line_no}行目"
        yield from _differ(
            f"{who}の打数", sum(x.kind not in NOT_AT_BAT for x in mine), line.at_bats
        )
        yield from _differ(f"{who}の安打", sum(x.kind in HITS for x in mine), line.hits)
        yield from _differ(f"{who}の打点", sum(x.rbi for x in mine), line.rbi)


def _pitching(game: GameRecord, side: Side) -> Iterator[str]:
    lines = [line for line in game.pitching if line.side is side]
    faced = [play for play in game.plays if play.side is side.other]
    attacked = sum(x.side is side.other for x in game.innings)
    outs = sum(x.outs for x in lines)
    # サヨナラとコールドでは、最後の回が3つのアウトの前に終わる
    if not OUTS_PER_INNING * (attacked - 1) <= outs <= OUTS_PER_INNING * attacked:
        yield f"{side}: 投球回の合計が、相手の攻撃した回の数と合わない"
    if any(x.earned_runs > x.runs for x in lines):
        yield f"{side}: 自責点が失点より多い"
    yield from _differ(f"{side}: 失点の合計", sum(x.runs for x in lines), game.runs_of(side.other))
    start = 0
    for line in lines:
        mine = [play.kind for play in faced[start : start + line.batters]]
        start += line.batters
        who = f"{side}: 投手{line.line_no}人目"
        yield from _differ(f"{who}の被安打", sum(x in HITS for x in mine), line.hits)
        yield from _differ(f"{who}の被本塁打", mine.count(Kind.HOME_RUN), line.home_runs)
        yield from _differ(f"{who}の四球", sum(x in WALKS for x in mine), line.walks)
        yield from _differ(f"{who}の死球", mine.count(Kind.HIT_BY_PITCH), line.hit_by_pitch)
        yield from _differ(f"{who}の三振", mine.count(Kind.STRIKEOUT), line.strikeouts)


def _decisions(game: GameRecord) -> Iterator[str]:
    home, visitor = game.home_runs or 0, game.visitor_runs or 0
    winner = None if home == visitor else Side.HOME if home > visitor else Side.VISITOR
    for decision, expected in (
        (Decision.WIN, winner),
        (Decision.LOSS, winner.other if winner else None),
    ):
        sides = [line.side for line in game.pitching if line.decision is decision]
        if sides != ([expected] if expected else []):
            yield f"投手の{decision}の印が、得点の勝ち負けと合わない"


def problems(game: GameRecord) -> tuple[str, ...]:
    """1試合の中で合わない所。成立しなかった試合は、選手の成績がないことだけを見る。"""
    if not game.status.has_result:
        extra = game.innings or game.batting or game.plays or game.pitching or game.ended_on
        return ("成立していない試合に、成績か終わった日が付いている",) if extra else ()
    found: list[str] = []
    if game.home_runs is None or game.visitor_runs is None or game.ended_on is None:
        found.append("終わった試合に、得点か終わった日がない")
    for side in Side:
        total = sum(x.runs for x in game.innings if x.side is side)
        found += _differ(f"{side}: 回ごとの得点の合計", total, game.runs_of(side))
        found += _batting(game, side)
        found += _pitching(game, side)
    found += _decisions(game)
    return tuple(found)


def against_schedule(game: GameRecord, row: ScheduledGame) -> tuple[str, ...]:
    """日程のページに出ている結果と合わない所。"""
    if game.key != row.key:
        return ("日程と試合のページで、試合が違う",)
    if game.status is Status.SUSPENDED:
        # 続きありの試合が日程でどう出るかは、まだ見たことがない。終わったあとに得点を比べる
        return ()
    if not game.status.has_result:
        return tuple(_differ("日程の試合の状態", row.status, game.status))
    return (
        *_differ("日程のホームの得点", row.home_runs, game.home_runs),
        *_differ("日程のビジターの得点", row.visitor_runs, game.visitor_runs),
    )
