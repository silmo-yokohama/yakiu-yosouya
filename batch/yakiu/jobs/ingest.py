# 仕様: PRC-morning, PRC-results, PRC-stop, PRC-trouble
# 設計: ARC-services, ARC-guards
"""NPB公式から、日程、結果、予告先発、公示を取り込む。"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Self

from yakiu.domain.checks import against_schedule, problems
from yakiu.domain.ended import ended_on
from yakiu.domain.game import ScheduledGame, Status
from yakiu.domain.pairing import RecordError, UnknownResultError
from yakiu.domain.teams import TEAMS
from yakiu.sources.npb_box import NotFinishedError, box_path, read_box
from yakiu.sources.npb_moves import moves_path, read_moves
from yakiu.sources.npb_schedule import read_schedule, schedule_path
from yakiu.sources.npb_starters import STARTERS_PATH, read_starters
from yakiu.store.database import Database
from yakiu.store.games import last_day, save_game, save_schedule, unsettled
from yakiu.store.notices import save_moves, save_starters
from yakiu.store.switches import Source, is_enabled

# さかのぼって試合を拾う日数。残せない試合を取り直すのも、この日数まで（DAT-games）
CATCH_UP_DAYS = 14


class StoppedError(RuntimeError):
    """スイッチが切れている。取り込みをしない。"""


@dataclass(frozen=True, slots=True)
class Tools:
    """取り込みに使う、外とのやりとり。"""

    database: Database
    # 住所を渡すと、ページの中身を返す
    fetch: Callable[[str], str]
    # 取ったページを、公開しない置き場に残す
    keep: Callable[[str, str], None]
    teams: Mapping[str, str] = field(default_factory=lambda: TEAMS)

    @classmethod
    def from_library(
        cls, database: Database, page: Callable[[str], str], teams: Mapping[str, str] = TEAMS
    ) -> Self:
        """記録集めに使う。写しは page の側（Library）が残すので、ここでは二重に残さない。"""
        return cls(database, page, lambda _path, _html: None, teams)

    def page(self, path: str) -> str:
        """1枚を取って残す。スイッチは1枚ごとに見るので、途中で切っても次の1枚から止まる。"""
        if not is_enabled(self.database, Source.NPB):
            message = "NPB公式の取り込みは止まっている"
            raise StoppedError(message)
        html = self.fetch(path)
        self.keep(path, html)
        return html


@dataclass(slots=True)
class Outcome:
    """取り込んだ結果。残さなかった試合は、理由と一緒に知らせる。"""

    saved: list[str] = field(default_factory=list)
    waiting: dict[str, str] = field(default_factory=dict)
    rejected: dict[str, Sequence[str]] = field(default_factory=dict)
    # 日数を過ぎても残せず、もう取り直さない試合。人が見る
    given_up: list[str] = field(default_factory=list)
    # 読めなかった打席の結果の書き方。読める言葉に足すかを決める材料
    unknown_words: set[str] = field(default_factory=set)


@dataclass(frozen=True, slots=True)
class Schedule:
    """月ごとの日程。1回の中で、同じページを2度取らない。"""

    tools: Tools
    months: dict[str, str] = field(default_factory=dict)

    def on(self, day: date) -> tuple[ScheduledGame, ...]:
        path = schedule_path(day)
        if path not in self.months:
            self.months[path] = self.tools.page(path)
        return read_schedule(self.months[path], day, teams=self.tools.teams)

    def catch_up(self, today: date) -> tuple[ScheduledGame, ...]:
        """前に取った日の次から今日までの日程を残し、今日の分を返す。"""
        last = last_day(self.tools.database, today - timedelta(days=1))
        if last:
            day = max(last + timedelta(days=1), today - timedelta(days=CATCH_UP_DAYS))
            while day < today:
                save_schedule(self.tools.database, self.on(day))
                day += timedelta(days=1)
        games = self.on(today)
        save_schedule(self.tools.database, games)
        return games


def take_morning(tools: Tools, today: date) -> tuple[ScheduledGame, ...]:
    """その日の日程と予告先発、前の日の公示を取る。"""
    games = Schedule(tools).catch_up(today)
    yesterday = today - timedelta(days=1)
    moves = read_moves(tools.page(moves_path(yesterday)), yesterday, teams=tools.teams)
    save_moves(tools.database, moves)
    # 全部の試合がもう中止なら、予告先発は要らない
    if any(game.status in (Status.SCHEDULED, None) for game in games):
        html = tools.page(STARTERS_PATH)
        save_starters(tools.database, read_starters(html, today, games, teams=tools.teams))
    return games


def take_results(tools: Tools, now: datetime, outcome: Outcome) -> None:
    """今日までの、まだ取り終えていない試合の結果を取る。now は日本の時刻。

    結果は、渡された outcome に1試合ずつ足す。途中で止まっても、そこまでに残した試合が分かる。
    """
    today = now.date()
    oldest = today - timedelta(days=CATCH_UP_DAYS)
    schedule = Schedule(tools)
    schedule.catch_up(today)
    for key, before in unsettled(tools.database, today).items():
        # ページに続きありと出た試合は、その年のうちは取る。
        # 終わった日の回に採点するため（PRC-trouble）
        limit = date(today.year, 1, 1) if before is Status.SUSPENDED else oldest
        if key.game_date < limit:
            outcome.given_up.append(key.game_id)
            continue
        row = next((game for game in schedule.on(key.game_date) if game.key == key), None)
        if row is None:
            outcome.rejected[key.game_id] = ("日程から試合が消えた",)
        elif key.game_date == today and row.status is Status.SCHEDULED and row.home_runs is None:
            outcome.waiting[key.game_id] = "まだ始まっていない"
        else:
            take_game(tools, row, outcome, ended=ended_on(key.game_date, now, before))


def take_game(tools: Tools, row: ScheduledGame, outcome: Outcome, *, ended: date) -> None:
    """1試合を取り、数字が全部合ったときだけ残す。終わった日は、呼ぶ側が決める（DAT-games）。"""
    key = row.key
    try:
        game = read_box(tools.page(box_path(key)), ended_on=ended, teams=tools.teams)
    except NotFinishedError as error:
        outcome.waiting[key.game_id] = str(error)
        return
    except RecordError as error:
        if isinstance(error, UnknownResultError):
            outcome.unknown_words.add(error.word)
        outcome.rejected[key.game_id] = (str(error),)
        return
    found = (*problems(game), *against_schedule(game, row))
    if found:
        outcome.rejected[key.game_id] = found
        return
    save_game(tools.database, game)
    if game.status.settled:
        outcome.saved.append(key.game_id)
    else:
        outcome.waiting[key.game_id] = "続きあり"
