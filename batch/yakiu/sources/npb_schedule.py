# 仕様: PRC-morning, PRC-trouble
# 設計: DAT-games
"""NPB公式の「試合日程・結果」のページ（月ごと）を読む。"""

import re
from collections.abc import Mapping
from datetime import date

from yakiu.domain.game import GameKey, ScheduledGame, Status
from yakiu.domain.teams import TEAMS
from yakiu.sources.page import Node, PageError, number, parse

COLUMNS = ["月日", "対戦カード", "球場・開始時間", "備考", "予告先発／責任投手"]
STATES = {"中止": Status.CANCELLED, "ノーゲーム": Status.NO_GAME}
# オールスターの2チームの記号。予想を出さないので読み飛ばす
ALL_STAR = {"cl", "pl"}


def schedule_path(day: date) -> str:
    return f"/games/{day.year}/schedule_{day.month:02}_detail.html"


def _row(row: Node, day: date, teams: Mapping[str, str]) -> ScheduledGame | None:
    links = [
        link
        for link in row.find_all("a")
        if link.attrs.get("href", "").startswith(f"/scores/{day.year}/{day:%m%d}/")
    ]
    found = (
        re.fullmatch(r"/scores/\d{4}/\d{4}/([a-z]+)-([a-z]+)-(\d+)/", links[0].attrs["href"])
        if len(links) == 1
        else None
    )
    if not found:
        # 試合の番号は住所から作る。住所のない試合は、番号を推測で付けない
        message = f"{day.isoformat()} の日程に、試合の住所のない行がある"
        raise PageError(message)
    if {found[1], found[2]} == ALL_STAR:
        return None
    if not {found[1], found[2]} <= set(teams.values()):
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
        key=GameKey(day, found[1], found[2], int(found[3])),
        place=row.one("div", class_="place").tight(),
        start_time=row.one("div", class_="time").tight(),
        status=state,
        home_runs=home_runs,
        visitor_runs=visitor_runs,
    )


def read_schedule(
    html: str, day: date, *, teams: Mapping[str, str] = TEAMS
) -> tuple[ScheduledGame, ...]:
    """その日の試合を読む。試合のない日は空を返す。"""
    page = parse(html)
    box = page.one("div", id_="schedule_detail")
    if [cell.tight() for cell in box.one("thead").one("tr").cells()] != COLUMNS:
        message = "日程の表の見出しが違う"
        raise PageError(message)
    if not any(node.tight() == f"{day.year}年" for node in page.find_all("h4")):
        message = f"{day.year}年の日程ではない"
        raise PageError(message)
    days = {row.attrs.get("id", "") for row in box.one("tbody").find_all("tr")}
    today = f"date{day:%m%d}"
    if not days or not all(re.fullmatch(r"date\d{4}", name) for name in days):
        message = "日程の行の形が違う"
        raise PageError(message)
    if today not in days:
        # 開幕の前と閉幕のあとの日は、行そのものがない。間の日が抜けるのは、形が違う
        if min(days) < today < max(days):
            message = f"日程に {day.isoformat()} の行がない"
            raise PageError(message)
        return ()
    rows = [row for row in box.one("tbody").find_all("tr") if row.attrs["id"] == today]
    # 試合のない日も、日付だけの行がある
    if len(rows) == 1 and not any(
        "/scores/" in a.attrs.get("href", "") for a in rows[0].find_all("a")
    ):
        if rows[0].find_all("div"):
            message = f"{day.isoformat()} の日程に、試合の住所のない行がある"
            raise PageError(message)
        return ()
    games = [_row(row, day, teams) for row in rows]
    return tuple(game for game in games if game)
