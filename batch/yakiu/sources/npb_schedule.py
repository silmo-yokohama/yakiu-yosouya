# 仕様: PRC-morning, PRC-trouble
# 設計: DAT-games
"""NPB公式の「試合日程・結果」のページ（月ごと）を読む。"""

import re
from calendar import monthrange
from collections.abc import Mapping, Sequence
from datetime import date, timedelta

from yakiu.domain.game import GameKey, ScheduledGame, Status
from yakiu.domain.teams import TEAMS
from yakiu.sources.npb_paths import read_game_path
from yakiu.sources.page import Node, PageError, number, parse

COLUMNS = ["月日", "対戦カード", "球場・開始時間", "備考", "予告先発／責任投手"]
# 責任投手の前に付く印
WINNER = "勝："
LOSER = "敗："
STATES = {"中止": Status.CANCELLED, "ノーゲーム": Status.NO_GAME}
# オールスターの2チームの記号。予想を出さないので読み飛ばす
ALL_STAR = {"cl", "pl"}


def schedule_path(day: date) -> str:
    return f"/games/{day.year}/schedule_{day.month:02}_detail.html"


def _keys(row: Node) -> list[GameKey]:
    keys = [read_game_path(link.attrs.get("href", "")) for link in row.find_all("a")]
    return [key for key in keys if key]


def _pitcher(row: Node, mark: str) -> str:
    """責任投手の短い名前。試合の前と引き分けは空。"""
    names = [x.tight() for x in row.find_all("div", class_="pit")]
    return next((x.removeprefix(mark) for x in names if x.startswith(mark)), "")


def _row(row: Node, day: date, teams: Mapping[str, str]) -> ScheduledGame | None:
    keys = [key for key in _keys(row) if key.game_date == day]
    if len(keys) != 1:
        # 試合の番号は住所から作る。住所のない試合は、番号を推測で付けない
        message = f"{day.isoformat()} の日程に、試合の住所のない行がある"
        raise PageError(message)
    key = keys[0]
    if {key.home, key.visitor} == ALL_STAR:
        return None
    if not {key.home, key.visitor} <= set(teams.values()):
        message = "日程に、知らない球団がある"
        raise PageError(message)
    state: Status | None = Status.SCHEDULED
    home_runs, visitor_runs = None, None
    cancels = row.find_all("div", class_="cancel")
    if cancels:
        name = cancels[0].tight()
        state = STATES.get(name)
    scores = [cell.tight() for c in ("score1", "score2") for cell in row.find_all("div", class_=c)]
    if any(scores):
        home_runs, visitor_runs = (number(score, "日程の得点") for score in scores)
    return ScheduledGame(
        key=key,
        place=row.one("div", class_="place").tight(),
        start_time=row.one("div", class_="time").tight(),
        status=state,
        home_runs=home_runs,
        visitor_runs=visitor_runs,
        winner=_pitcher(row, WINNER),
        loser=_pitcher(row, LOSER),
    )


def _rows(html: str, day: date) -> list[Node]:
    """その月の、日程の表の行。"""
    page = parse(html)
    box = page.one("div", id_="schedule_detail")
    if [cell.tight() for cell in box.one("thead").one("tr").cells()] != COLUMNS:
        message = "日程の表の見出しが違う"
        raise PageError(message)
    if not any(node.tight() == f"{day.year}年" for node in page.find_all("h4")):
        message = f"{day.year}年の日程ではない"
        raise PageError(message)
    rows = box.one("tbody").find_all("tr")
    days = {row.attrs.get("id", "") for row in rows}
    if not days or not all(re.fullmatch(r"date\d{4}", name) for name in days):
        message = "日程の行の形が違う"
        raise PageError(message)
    return rows


def _games_on(
    month: Sequence[Node], day: date, teams: Mapping[str, str]
) -> tuple[ScheduledGame, ...]:
    days = {row.attrs["id"] for row in month}
    today = f"date{day:%m%d}"
    if today not in days:
        # 開幕の前と閉幕のあとの日は、行そのものがない。間の日が抜けるのは、形が違う
        if min(days) < today < max(days):
            message = f"日程に {day.isoformat()} の行がない"
            raise PageError(message)
        return ()
    rows = [row for row in month if row.attrs["id"] == today]
    # 試合のない日も、日付だけの行がある
    if len(rows) == 1 and not _keys(rows[0]):
        if rows[0].find_all("div"):
            message = f"{day.isoformat()} の日程に、試合の住所のない行がある"
            raise PageError(message)
        return ()
    games = [_row(row, day, teams) for row in rows]
    return tuple(game for game in games if game)


def read_schedule(
    html: str, day: date, *, teams: Mapping[str, str] = TEAMS
) -> tuple[ScheduledGame, ...]:
    """その日の試合を読む。試合のない日は空を返す。"""
    return _games_on(_rows(html, day), day, teams)


def read_month(
    html: str, first: date, *, teams: Mapping[str, str] = TEAMS
) -> tuple[ScheduledGame, ...]:
    """その月の試合を、日付の順に全部読む。first は月の初めの日。"""
    rows = _rows(html, first)
    days = (first + timedelta(days=n) for n in range(monthrange(first.year, first.month)[1]))
    return tuple(game for day in days for game in _games_on(rows, day, teams))
