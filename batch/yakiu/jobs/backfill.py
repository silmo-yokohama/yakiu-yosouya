# 仕様: PRC-backfill, PRC-stop
# 設計: ARC-services, DAT-games
"""昨季の公式戦の記録を、1日に決めた枚数ずつ集める。途中で止めても、続きから取れる。"""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

from yakiu.domain.game import ScheduledGame, Status
from yakiu.domain.season import COUNTED
from yakiu.domain.teams import TEAMS
from yakiu.jobs.ingest import Outcome, Tools, take_game
from yakiu.sources.fetch import NPB_HOST, FetchError, PageLimitError
from yakiu.sources.npb_schedule import read_month, schedule_path
from yakiu.store.database import Database
from yakiu.store.games import FinalScore, final_scores, save_schedule

PAGES_A_DAY = 50
# 知らせ終えた試合と理由を残すファイル
TOLD = "backfill/told.json"


@dataclass(frozen=True, slots=True)
class Season:
    """集める年。公式戦は、日程の早いほうから games 試合。そのあとの試合は集めない。"""

    year: int
    months: range
    games: int
    # 費用の検証に使う、先に集める分の最後の日
    first_part: date


LAST_SEASON = Season(2026, range(3, 11), 858, date(2026, 7, 5))


class RefusedTodayError(RuntimeError):
    """今日はもう、ページを取れずに止めた。同じ日のうちは取りに行かない。"""


class SeasonError(RuntimeError):
    """日程にある公式戦の数が、決めた数に足りない。"""


class Shelf(Protocol):
    """公開しない置き場。"""

    def read(self, name: str) -> str | None: ...
    def write(self, name: str, text: str) -> None: ...


@dataclass(slots=True)
class Library:
    """写しがあれば写しを、なければ取得元を読む。取得元を読む枚数は、1日の分をまとめて数える。"""

    shelf: Shelf
    # 枚数を渡すと、その枚数まで取る窓口を返す
    open_pages: Callable[[int], Callable[[str], str]]
    today: date
    # この回に、取得元から取った枚数
    taken: int = field(default=0, init=False)
    _fetch: Callable[[str], str] = field(init=False)
    _pages: int = field(init=False)
    _refused: bool = field(init=False)

    def __post_init__(self) -> None:
        note = json.loads(self.shelf.read(self._note) or '{"pages": 0, "refused": false}')
        self._pages, self._refused = int(note["pages"]), bool(note["refused"])
        self._fetch = self.open_pages(max(PAGES_A_DAY - self._pages, 0))

    @property
    def _note(self) -> str:
        return f"backfill/{self.today.isoformat()}.json"

    def _write_note(self) -> None:
        note = {"pages": self._pages, "refused": self._refused}
        self.shelf.write(self._note, json.dumps(note))

    def page(self, path: str) -> str:
        name = f"{NPB_HOST}{path}"
        copy = self.shelf.read(name)
        if copy is not None:
            return copy
        if self._refused:
            message = "今日は取得元のページを取れずに止めたので、もう取りに行かない"
            raise RefusedTodayError(message)
        if self._pages >= PAGES_A_DAY:
            message = f"今日の{PAGES_A_DAY}枚を取り終えた"
            raise PageLimitError(message)
        # 途中で打ち切られても枚数が減らないよう、取る前に数える
        self._pages += 1
        self._write_note()
        try:
            html = self._fetch(path)
        except FetchError:
            self._refused = True
            self._write_note()
            raise
        self.shelf.write(name, html)
        self.taken += 1
        return html


@dataclass(frozen=True, slots=True)
class Progress:
    """集め終わりまでの残り。"""

    # まだ残していない試合の数。全部と、先に集める分
    left: int
    left_in_first_part: int
    # 残した得点か試合の種類が、日程の公式戦と合わない試合
    differing: Sequence[str]


def _differs(row: ScheduledGame, score: FinalScore) -> bool:
    return (row.home_runs, row.visitor_runs) != (score.home_runs, score.visitor_runs) or (
        score.competition not in COUNTED
    )


def _regular_games(tools: Tools, season: Season) -> tuple[ScheduledGame, ...]:
    """公式戦のうち、成立した試合。中止とノーゲームは記録がないので、ページを取らない。"""
    played: list[ScheduledGame] = []
    for month in season.months:
        first = date(season.year, month, 1)
        for row in read_month(tools.page(schedule_path(first)), first, teams=tools.teams):
            if len(played) == season.games:
                return tuple(played)
            if row.status in (Status.CANCELLED, Status.NO_GAME):
                continue
            if row.status is None or row.home_runs is None:
                # 読み飛ばすと、公式戦のあとの試合が代わりに入り、抜けに気づけない
                message = f"{row.key.game_id} が成立したかどうかを、日程から読めない"
                raise SeasonError(message)
            played.append(row)
    if len(played) < season.games:
        message = f"日程にある成立した試合が{len(played)}で、{season.games}に足りない"
        raise SeasonError(message)
    return tuple(played)


def collect(
    database: Database,
    library: Library,
    outcome: Outcome,
    season: Season = LAST_SEASON,
    *,
    teams: Mapping[str, str] = TEAMS,
) -> Progress:
    """まだ残していない試合を、古い日から集める。今日の枚数に届いたら、そこで終わる。

    結果は、渡された outcome に1試合ずつ足す。途中で止まっても、残せなかった試合が分かる。
    """
    # 写しは library が残すので、ここでは二重に残さない
    tools = Tools(database, library.page, lambda _path, _html: None, teams)
    rows = _regular_games(tools, season)
    done = final_scores(database, season.year)
    for row in rows:
        if row.key.game_id in done:
            continue
        try:
            # 昨季に、別の日へ続いた試合はない。終わった日は、始まった日になる
            take_game(tools, row, outcome, ended=row.key.game_date)
        except PageLimitError:
            break
    done = final_scores(database, season.year)
    left = [row for row in rows if row.key.game_id not in done]
    return Progress(
        left=len(left),
        left_in_first_part=sum(row.key.game_date <= season.first_part for row in left),
        differing=[
            row.key.game_id
            for row in rows
            if row.key.game_id in done and _differs(row, done[row.key.game_id])
        ],
    )


class _CopiesOnly:
    """写しだけを読む。取得元には行かない。"""

    def __init__(self, shelf: Shelf) -> None:
        self._shelf = shelf

    def page(self, path: str) -> str:
        copy = self._shelf.read(f"{NPB_HOST}{path}")
        if copy is None:
            message = "写しがない"
            raise PageLimitError(message)
        return copy


def restore(
    database: Database,
    shelf: Shelf,
    outcome: Outcome,
    season: Season = LAST_SEASON,
    *,
    teams: Mapping[str, str] = TEAMS,
) -> tuple[ScheduledGame, ...]:
    """集めてある写しから記録を作り直し、写しの続いている所までの日程を返す。

    最後の日は、その日の試合が全部そろっていないことがあるので、入れない。
    """
    tools = Tools(database, _CopiesOnly(shelf).page, lambda _path, _html: None, teams)
    rows = _regular_games(tools, season)
    done = final_scores(database, season.year)
    save_schedule(database, [x for x in rows if x.key.game_id not in done])
    for row in rows:
        if row.key.game_id in done:
            continue
        try:
            take_game(tools, row, outcome, ended=row.key.game_date)
        except PageLimitError:
            return tuple(x for x in rows if x.key.game_date < row.key.game_date)
    return rows


def tell_new_problems(shelf: Shelf, outcome: Outcome, tell: Callable[[str], None]) -> None:
    """残せない試合と理由を知らせる。毎日読み直すので、前と同じ理由は知らせない。"""
    told: dict[str, str] = json.loads(shelf.read(TOLD) or "{}")
    problems = {
        **outcome.waiting,
        **{game_id: "。".join(reasons) for game_id, reasons in outcome.rejected.items()},
    }
    fresh = {key: reason for key, reason in problems.items() if told.get(key) != reason}
    if fresh:
        tell("\n".join(f"{key}: {reason}" for key, reason in fresh.items()))
        shelf.write(TOLD, json.dumps(told | fresh, ensure_ascii=False))
