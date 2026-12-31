# 仕様: PRC-materials
# 設計: DAT-moves
"""NPB公式の「出場選手登録および登録抹消」のページ（1日ごと）を読む。"""

from collections.abc import Mapping
from datetime import date

from yakiu.domain.game import MoveKind, RosterMove
from yakiu.domain.teams import TEAMS
from yakiu.sources.npb_paths import read_player_path
from yakiu.sources.page import PageError, parse, player_id

KINDS = {"出場選手登録": MoveKind.REGISTERED, "出場選手登録抹消": MoveKind.REMOVED}
CELLS = 4


def moves_path(day: date) -> str:
    return f"/announcement/roster/roster_{day:%m%d}.html"


def read_moves(html: str, day: date, *, teams: Mapping[str, str] = TEAMS) -> tuple[RosterMove, ...]:
    """その日の登録と抹消を読む。1件もない日は空を返す。"""
    page = parse(html)
    title = f"{day.year}年{day.month}月{day.day}日の出場選手登録、登録抹消"
    if not any(node.tight() == title for node in page.find_all("h4")):
        message = f"{day.isoformat()} の公示ではない"
        raise PageError(message)
    moves: list[RosterMove] = []
    boxes = page.find_all("div", class_="half_inner_wrap")
    if not boxes and any(read_player_path(a.attrs.get("href", "")) for a in page.find_all("a")):
        message = "公示の枠がないのに、選手が載っている"
        raise PageError(message)
    for box in boxes:
        kind = KINDS.get(box.one("h5").tight())
        if kind is None:
            message = "公示の種類を知らない"
            raise PageError(message)
        for row in box.find_all("tr"):
            values = row.cells()
            team = teams.get(values[0].tight()) if len(values) == CELLS else None
            if team is None:
                message = "公示の行の形が違う"
                raise PageError(message)
            moves.append(
                RosterMove(
                    move_date=day,
                    team=team,
                    kind=kind,
                    player_id=player_id(values[3]),
                    name=values[3].text(),
                    position=values[1].tight(),
                )
            )
    return tuple(moves)
