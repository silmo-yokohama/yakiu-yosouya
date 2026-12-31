# 仕様: PRC-trouble, PRC-results
# 設計: DAT-games, DAT-batting, DAT-plays, DAT-pitching
"""NPB公式の「投打成績」のページを読む。1試合の記録は、この1ページで足りる。"""

import re
from collections.abc import Mapping
from datetime import date

from yakiu.domain.game import (
    OUTS_PER_INNING,
    BattingLine,
    Competition,
    Decision,
    GameKey,
    GameRecord,
    InningRuns,
    PitchingLine,
    PlateAppearance,
    Side,
    Status,
)
from yakiu.domain.pairing import Cell, pair
from yakiu.domain.teams import TEAMS
from yakiu.sources.npb_paths import game_path
from yakiu.sources.npb_result import read_result
from yakiu.sources.page import Node, PageError, number, parse, player_id

REGULATION = 9
BATTING_HEAD = ["", "守備", "選手", "打数", "得点", "安打", "打点", "盗塁"]
PITCHING_HEAD = [
    *("", "投手", "投球数", "打者", "投球回", "安打", "本塁打", "四球", "死球", "三振"),
    *("暴投", "ボーク", "失点", "自責点"),
]
LINE_TAIL = ["計", "H", "E"]
MARKS = {
    "": Decision.NONE,
    "○": Decision.WIN,
    "●": Decision.LOSS,
    "S": Decision.SAVE,
    "H": Decision.HOLD,
}
# 投球回の端数と、アウトの数
FRACTIONS = {"": 0, "+": 0, ".1": 1, ".2": 2}
# 表の id の頭の字。上がビジター、下がホーム
TABLES = {Side.VISITOR: "t", Side.HOME: "b"}


def box_path(key: GameKey) -> str:
    return f"{game_path(key)}box.html"


class NotFinishedError(ValueError):
    """試合がまだ終わっていないか、知らない状態になっている。この回では取らない。"""


def _title(page: Node, teams: Mapping[str, str]) -> tuple[GameKey, Competition]:
    head = page.one("div", class_="game_tit")
    day = re.match(r"(\d{4})年(\d{1,2})月(\d{1,2})日", head.one("time").tight())
    title = re.fullmatch(
        r"【(?P<name>.+?)】(?P<home>.+?)vs(?P<visitor>.+?)(?:第(?P<a>\d+)戦|(?P<b>\d+)回戦)",
        head.one("h3").tight(),
    )
    if not day or not title or title["home"] not in teams or title["visitor"] not in teams:
        message = "試合の見出しの形が違う"
        raise PageError(message)
    key = GameKey(
        game_date=date(int(day[1]), int(day[2]), int(day[3])),
        home=teams[title["home"]],
        visitor=teams[title["visitor"]],
        round_no=int(title["a"] or title["b"]),
    )
    return key, _competition(title["name"])


def _competition(name: str) -> Competition:
    if name.endswith("交流戦"):
        return Competition.INTERLEAGUE
    if name.endswith("リーグ公式戦"):
        return Competition.REGULAR
    if name.startswith("CS"):
        return Competition.CLIMAX
    if name.endswith("日本シリーズ"):
        return Competition.JAPAN_SERIES
    message = "取り込む種類の試合ではない"
    raise PageError(message)


def _status(page: Node) -> Status:
    found = re.match(r"【(.+?)】", page.one("p", class_="game_info").tight())
    if not found:
        message = "試合の状態の形が違う"
        raise PageError(message)
    for word, status in (
        ("ノーゲーム", Status.NO_GAME),
        # 「中止によりサスペンデッド」のように並んだとき、もう取りに行かない側に倒さない
        ("サスペンデッド", Status.SUSPENDED),
        ("中止", Status.CANCELLED),
        ("コールド", Status.CALLED),
        ("試合終了", Status.FINAL),
    ):
        if word in found[1]:
            return status
    message = f"終わっていないか、知らない状態: {found[1][:20]}"
    raise NotFinishedError(message)


def _innings(page: Node) -> tuple[tuple[InningRuns, ...], dict[Side, int]]:
    head, *rows = page.one("table", id_="tablefix_ls").find_all("tr")
    columns = [cell.tight() for cell in head.cells()]
    count = len(columns) - 1 - len(LINE_TAIL)
    if (
        columns != ["", *(str(n) for n in range(1, count + 1)), *LINE_TAIL]
        or len(rows) != len(Side)
        or any(len(row.cells()) != len(columns) for row in rows)
    ):
        message = "回ごとの得点の表の形が違う"
        raise PageError(message)
    innings: list[InningRuns] = []
    totals: dict[Side, int] = {}
    for side, row in zip(Side, rows, strict=True):
        values = [cell.tight() for cell in row.cells()][1:]
        totals[side] = number(values[count], "得点の計")
        for inning, value in enumerate(values[:count], 1):
            # サヨナラは「1x」、攻撃しなかった回は「x」、コールドのあとの回は空
            runs = value.removesuffix("x")
            if runs:
                innings.append(InningRuns(side, inning, number(runs, "回の得点")))
    return tuple(innings), totals


def _batting(page: Node, side: Side) -> tuple[tuple[BattingLine, ...], list[Cell]]:
    table = page.one("table", id_=f"tablefix_{TABLES[side]}_b")
    head = [cell.tight() for cell in table.one("thead").one("tr").cells()]
    columns: list[int] = []
    for name in head[len(BATTING_HEAD) :]:
        # 打者が一巡した回は、見出しが空の列が足される
        columns.append(number(name, "回の見出し") if name else columns[-1] if columns else 0)
    if head[: len(BATTING_HEAD)] != BATTING_HEAD or sorted(set(columns)) != list(
        range(1, max(columns, default=0) + 1)
    ):
        message = "打撃成績の表の見出しが違う"
        raise PageError(message)
    lines: list[BattingLine] = []
    cells: list[Cell] = []
    slot = 0
    for line_no, row in enumerate(table.one("tbody").find_all("tr"), 1):
        values = row.cells()
        if len(values) != len(head):
            message = "打撃成績の行の、ますの数が違う"
            raise PageError(message)
        # 途中から出た選手の行は、打順が空
        slot = number(values[0].tight(), "打順") if values[0].tight() else slot
        batter = player_id(values[2])
        at_bats, runs, hits, rbi, steals = (
            number(cell.tight(), "打撃成績") for cell in values[3 : len(BATTING_HEAD)]
        )
        lines.append(
            BattingLine(
                side=side,
                line_no=line_no,
                slot=slot,
                player_id=batter,
                name=values[2].tight(),
                positions=values[1].tight(),
                at_bats=at_bats,
                runs=runs,
                hits=hits,
                rbi=rbi,
                steals=steals,
            )
        )
        for column, cell in enumerate(values[len(BATTING_HEAD) :]):
            if cell.tight() != "-":
                kind, direction, driven = read_result(cell.tight())
                cells.append(Cell(column, columns[column], slot, batter, kind, direction, driven))
    return tuple(lines), cells


def _outs(cell: Node) -> int:
    inner = cell.one("tr").cells()
    fraction = inner[1].tight() if len(inner) == len(("回", "端数")) else "?"
    if fraction not in FRACTIONS:
        message = "投球回の形が違う"
        raise PageError(message)
    return number(inner[0].tight(), "投球回") * OUTS_PER_INNING + FRACTIONS[fraction]


def _pitching(page: Node, side: Side) -> tuple[PitchingLine, ...]:
    table = page.one("table", id_=f"tablefix_{TABLES[side]}_p")
    # 投球回のますの中にも表があるので、見出しと本体のすぐ下の行だけを見る
    if [cell.tight() for cell in table.one("thead").one("tr").cells()] != PITCHING_HEAD:
        message = "投手成績の表の見出しが違う"
        raise PageError(message)
    bodies = [node for node in table.children if isinstance(node, Node) and node.tag == "tbody"]
    lines: list[PitchingLine] = []
    for row in (node for body in bodies for node in body.children if isinstance(node, Node)):
        values = row.cells()
        mark = values[0].tight() if len(values) == len(PITCHING_HEAD) else "?"
        if mark not in MARKS:
            message = "投手成績の行の形が違う"
            raise PageError(message)
        pitches, batters = (number(cell.tight(), "投手成績") for cell in values[2:4])
        hits, home_runs, walks, hit_by_pitch, strikeouts, wild, balks, runs, earned = (
            number(cell.tight(), "投手成績") for cell in values[5:]
        )
        lines.append(
            PitchingLine(
                side=side,
                line_no=len(lines) + 1,
                player_id=player_id(values[1]),
                name=values[1].tight(),
                decision=MARKS[mark],
                pitches=pitches,
                batters=batters,
                outs=_outs(values[4]),
                hits=hits,
                home_runs=home_runs,
                walks=walks,
                hit_by_pitch=hit_by_pitch,
                strikeouts=strikeouts,
                wild_pitches=wild,
                balks=balks,
                runs=runs,
                earned_runs=earned,
            )
        )
    return tuple(lines)


def read_box(
    html: str, *, ended_on: date | None = None, teams: Mapping[str, str] = TEAMS
) -> GameRecord:
    """1試合の記録を読む。続きをやった試合のときだけ、終わった日を渡す。"""
    page = parse(html)
    key, competition = _title(page, teams)
    place = page.one("div", class_="game_tit").one("span", class_="place").tight()
    status = _status(page)
    if not status.has_result:
        return GameRecord(key, competition, place, status)
    innings, totals = _innings(page)
    if max((x.inning for x in innings), default=0) < REGULATION:
        # 状態の書き方が「試合終了」でも、9回まで進まずに成立していればコールド
        status = Status.CALLED
    batting: list[BattingLine] = []
    pitching = {side: _pitching(page, side) for side in Side}
    plays: list[PlateAppearance] = []
    for side in Side:
        lines, cells = _batting(page, side)
        batting += lines
        plays += pair(side, cells, pitching[side.other])
    return GameRecord(
        key=key,
        competition=competition,
        place=place,
        status=status,
        ended_on=ended_on or key.game_date,
        home_runs=totals[Side.HOME],
        visitor_runs=totals[Side.VISITOR],
        innings=innings,
        batting=tuple(batting),
        plays=tuple(plays),
        pitching=(*pitching[Side.VISITOR], *pitching[Side.HOME]),
    )
