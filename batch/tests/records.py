# 仕様: docs/development/quality.md#テスト
"""計算のテストに使う、架空の試合の記録。球団の記号は、リーグを引くために本物と同じものを使う。"""

from collections.abc import Sequence
from datetime import date, timedelta

from yakiu.domain.game import (
    BattingLine,
    Competition,
    Decision,
    GameKey,
    GameRecord,
    Kind,
    PitchingLine,
    PlateAppearance,
    Side,
    Status,
)

OPENING = date(2031, 4, 1)
# セ・リーグに指名打者のなかった年の開幕
WITHOUT_DH = date(2026, 4, 1)
FIELD = ("捕", "一", "二", "三", "遊", "左", "中", "右", "指")


def nine(*changes: tuple[int, str]) -> list[str]:
    """打順のとおりの9人。changes で、打順と入れ替える選手を渡す。守備位置は FIELD の順。"""
    players = [f"選手{slot}" for slot in range(1, 10)]
    for slot, player in changes:
        players[slot - 1] = player
    return players


def batting(
    side: Side, players: Sequence[str], left: Sequence[int] = (), positions: Sequence[str] = FIELD
) -> tuple[BattingLine, ...]:
    """left の打順の選手は、途中でほかの選手と代わる。"""
    rows = []
    for slot, (player, position) in enumerate(zip(players, positions, strict=True), 1):
        rows.append((slot, player, f"({position})"))
        if slot in left:
            rows.append((slot, f"控え{slot}", position))
    return tuple(
        BattingLine(side, line_no, slot, player, player, text, 0, 0, 0, 0, 0)
        for line_no, (slot, player, text) in enumerate(rows, 1)
    )


def pitching(side: Side, line_no: int, player: str, outs: int, runs: int) -> PitchingLine:
    counts = (0, 0, outs, 0, 0, 0, 0, 0, 0, 0, runs, runs)
    return PitchingLine(side, line_no, player, player, Decision.NONE, *counts)


def play(side: Side, seq: int, slot: int, batter: str, kind: Kind) -> PlateAppearance:
    return PlateAppearance(side, seq, 1, slot, batter, "相手", kind, "", 0)


def record(  # noqa: PLR0913 架空の試合を1行で書くため
    offset: int,
    home: str,
    visitor: str,
    score: tuple[int, int] | None,
    *,
    starters: tuple[str, str] = ("先発甲", "先発乙"),
    competition: Competition = Competition.REGULAR,
    status: Status = Status.FINAL,
    lines: tuple[BattingLine, ...] = (),
    plays: tuple[PlateAppearance, ...] = (),
    ended: int | None = None,
    opening: date = OPENING,
) -> GameRecord:
    """score と starters は、ホーム、ビジターの順。

    先発は6回で失点の全部を取られ、残りは救援が投げる。
    """
    day = opening + timedelta(days=offset)
    played = score is not None and status.has_result
    runs = score if score and played else (None, None)
    staff: list[PitchingLine] = []
    if score and played:
        for side, starter, lost in (
            (Side.HOME, starters[0], score[1]),
            (Side.VISITOR, starters[1], score[0]),
        ):
            staff += [
                pitching(side, 1, starter, 18, lost),
                pitching(side, 2, f"救援{home}{visitor}{side}", 9, 0),
            ]
    return GameRecord(
        key=GameKey(day, home, visitor, offset + 1),
        competition=competition,
        place="見本",
        status=status,
        ended_on=opening + timedelta(days=offset if ended is None else ended) if played else None,
        home_runs=runs[0],
        visitor_runs=runs[1],
        batting=lines,
        plays=plays,
        pitching=tuple(staff),
    )
