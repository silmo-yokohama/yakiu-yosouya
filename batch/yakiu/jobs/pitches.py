# 仕様: PRC-pitches, PRC-stop
# 設計: ARC-services, DAT-pages
"""スポーツナビから、選んだ打席の1球ごとの記録だけを読む。

読めなくても失敗にせず、止めたわけを返す。予想と答え合わせは、これがなくても出るため。
"""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date

from yakiu.domain.game import GameRecord
from yakiu.domain.pitches import (
    Group,
    Pitch,
    Scene,
    Spot,
    agrees,
    spots_to_read,
    worth_going_on,
)
from yakiu.domain.source import Source
from yakiu.sources.fetch import NOT_FOUND, REFUSALS, FetchError, PageLimitError
from yakiu.sources.page import PageError
from yakiu.sources.robots import ROBOTS_PATH, Rule, is_allowed, rules_of
from yakiu.sources.sportsnavi import (
    NOT_FOUND_PAGE,
    Pair,
    at_bat_path,
    pair_of,
    read_at_bat,
    read_week,
    week_path,
)
from yakiu.store.database import Database
from yakiu.store.pages import Page, State, is_refused, page_of, save_page, states_on
from yakiu.store.switches import is_enabled

# 1日に読む枚数の上限（PRC-pitches）。robots.txt と日程も数える
PAGES_A_DAY = 20
_SOURCE = Source.SPORTSNAVI


@dataclass(slots=True)
class Taken:
    """読んだ結果。数だけを持ち、中身は持たない。"""

    pages: int = 0
    at_bats: int = 0
    # NPB公式の記録と合わず、使わなかった打席
    different: int = 0
    # 途中で止めたわけ。最後まで読めたら空
    stopped: str = ""
    # 人に知らせるか。枚数を使い切ったときや、前に知らせたあとの回では知らせない
    alarming: bool = False


class _StopError(RuntimeError):
    """この回は、もう読まない。"""

    def __init__(self, why: str, *, alarming: bool = False) -> None:
        super().__init__(why)
        self.alarming = alarming


@dataclass(slots=True)
class _Reader:
    database: Database
    fetch: Callable[[str], str]
    today: date
    taken: Taken = field(default_factory=Taken)
    _robots: Sequence[Rule] | None = None

    def check(self) -> None:
        """この回に読み始めてよいか。"""
        if is_refused(self.database, _SOURCE):
            why = "前に断られた。スイッチを入れ直すまで読まない"
            raise _StopError(why)
        if State.FAILED in states_on(self.database, _SOURCE, self.today):
            why = "今日はもう、読めずに止めた"
            raise _StopError(why)

    def _save(self, path: str, state: State, found: object = None) -> None:
        text = "" if found is None else json.dumps(found, ensure_ascii=False)
        save_page(self.database, _SOURCE, path, self.today, Page(state, text))

    def _take(self, path: str) -> str:
        """1枚を取る。スイッチと枚数は1枚ごとに見る。取る前に残すので、打ち切られても数え漏らさない。"""
        if not is_enabled(self.database, _SOURCE):
            why = "スイッチが切れている"
            raise _StopError(why)
        if len(states_on(self.database, _SOURCE, self.today)) >= PAGES_A_DAY:
            why = "今日の枚数を読み終えた"
            raise _StopError(why)
        self._save(path, State.READING)
        self.taken.pages += 1
        try:
            return self.fetch(path)
        except PageLimitError as error:
            raise _StopError(str(error)) from error

    def _stop_for(self, path: str, error: FetchError | PageError) -> _StopError:
        """読めなかったことを残し、この回を止める例外を返す。"""
        refused = isinstance(error, FetchError) and error.status in REFUSALS
        self._save(path, State.REFUSED if refused else State.FAILED)
        return _StopError("断られた" if refused else f"読めない。{error}", alarming=True)

    def robots(self) -> Sequence[Rule]:
        """今日の robots.txt。決まりは変わるので、これだけは毎日1回読み直す。"""
        if self._robots is not None:
            return self._robots
        known = page_of(self.database, _SOURCE, ROBOTS_PATH, since=self.today)
        if known and not known.found:
            why = "今日の robots.txt の中身が残っていない"
            raise _StopError(why)
        if known:
            self._robots = [(bool(x), str(y)) for x, y in json.loads(known.found)]
            return self._robots
        try:
            text = self._take(ROBOTS_PATH)
        except FetchError as error:
            # robots.txt がないサイトは、何も断っていないと見る（RFC 9309）
            if error.status != NOT_FOUND and error.location != NOT_FOUND_PAGE:
                raise self._stop_for(ROBOTS_PATH, error) from error
            text = ""
        # 本文は写しになるので残さない
        self._robots = rules_of(text)
        self._save(ROBOTS_PATH, State.READ, self._robots)
        return self._robots

    def _read[T](self, path: str, read: Callable[[str], T]) -> T:
        """まだ読んでいないページを取り、決めた形に直す。"""
        if not is_allowed(self.robots(), path):
            self._save(path, State.REFUSED)
            why = "robots.txt が断っている"
            raise _StopError(why, alarming=True)
        try:
            return read(self._take(path))
        except (FetchError, PageError) as error:
            raise self._stop_for(path, error) from error

    def number(self, game: GameRecord) -> str | None:
        """その試合の、スポーツナビでの番号。日程になければ空。"""
        day = game.key.game_date
        path = week_path(day)
        known = page_of(self.database, _SOURCE, path)
        if known and not known.found:
            # もう読み直さないので、この週の打席は読めないまま
            why = "この週の日程は、前に読めなかったか、消した"
            raise _StopError(why)
        if known:
            return _number_in(json.loads(known.found), game)
        read = self._read(path, lambda html: read_week(html, day))
        week = {
            x.isoformat(): {_pair_text(pair): no for pair, no in games.items()}
            for x, games in read.items()
        }
        self._save(path, State.READ, week)
        return _number_in(week, game)

    def at_bat(self, path: str, game: GameRecord, spot: Spot) -> Sequence[Pitch] | None:
        """1打席ぶん。NPB公式の記録と合わなければ、使わずに空を返す。"""
        known = page_of(self.database, _SOURCE, path)
        if known:
            return pitches_from(known)
        found = self._read(path, read_at_bat)
        if not agrees(found, game, spot):
            self._save(path, State.DIFFERENT)
            self.taken.different += 1
            return None
        self._save(path, State.READ, [asdict(x) for x in found.pitches])
        self.taken.at_bats += 1
        return found.pitches


def take_pitches(
    database: Database, fetch: Callable[[str], str], games: Sequence[GameRecord], today: date
) -> Taken:
    """games の中の選んだ打席を、今日の枚数まで読む。続きは、次に動かしたときに読む。"""
    reader = _Reader(database, fetch, today)
    groups = [(game, group) for game in games for group in spots_to_read(game)]
    try:
        reader.check()
        # 決勝点の打席を、全部の試合で先に読む
        for game, group in sorted(groups, key=lambda x: x[1].scene is not Scene.DECIDING):
            number = reader.number(game)
            if number:
                _read_group(reader, number, game, group)
    except _StopError as error:
        reader.taken.stopped, reader.taken.alarming = str(error), error.alarming
    return reader.taken


def _read_group(reader: _Reader, number: str, game: GameRecord, group: Group) -> None:
    for spot in group.spots:
        pitches = reader.at_bat(at_bat_path(number, spot), game, spot)
        if pitches is None or not worth_going_on(group.scene, pitches):
            return


def known_pitches(database: Database, game: GameRecord) -> Mapping[Spot, Sequence[Pitch]]:
    """もう読んである打席だけ。スポーツナビには読みに行かない。止めているときは空。"""
    if not is_enabled(database, _SOURCE):
        return {}
    week = page_of(database, _SOURCE, week_path(game.key.game_date))
    number = _kept_number(week, game) if week else None
    if not number:
        return {}
    pages = {
        spot: page_of(database, _SOURCE, at_bat_path(number, spot))
        for group in spots_to_read(game)
        for spot in group.spots
    }
    found = {spot: pitches_from(page) for spot, page in pages.items() if page}
    return {spot: pitches for spot, pitches in found.items() if pitches}


def pitches_from(page: Page) -> tuple[Pitch, ...] | None:
    """残してある1打席ぶん。使えないページなら空。"""
    if page.state is not State.READ or not page.found:
        return None
    try:
        return tuple(Pitch(**x) for x in json.loads(page.found))
    except (ValueError, TypeError):
        # 前の形で残したものか、壊れたもの。なくてもよい補いなので、答え合わせを止めない
        return None


def _number_in(week: Mapping[str, Mapping[str, str]], game: GameRecord) -> str | None:
    """残した1週間の日程から引く、試合の番号。"""
    return week.get(game.key.game_date.isoformat(), {}).get(_pair_text(pair_of(game.key)))


def _kept_number(week: Page, game: GameRecord) -> str | None:
    """残してある日程から引く、試合の番号。消したか、読めない形なら空。"""
    try:
        return _number_in(json.loads(week.found), game)
    except (ValueError, AttributeError):
        return None


def _pair_text(pair: Pair) -> str:
    return "-".join(sorted(pair))
