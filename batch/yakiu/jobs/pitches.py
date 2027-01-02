# 仕様: PRC-pitches, PRC-stop
# 設計: ARC-services, DAT-pages
"""スポーツナビから、選んだ打席の1球ごとの記録だけを読む。

読めなくても失敗にせず、止めたわけを返す。予想と答え合わせは、これがなくても出るため。
"""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date

from yakiu.domain.game import GameRecord, Kind
from yakiu.domain.pitches import (
    LEAST_TO_STRIKE_OUT,
    Pitch,
    Spot,
    same_name,
    spots_to_read,
    worth_going_on,
)
from yakiu.domain.source import Source
from yakiu.sources.fetch import REFUSALS, FetchError
from yakiu.sources.page import PageError
from yakiu.sources.robots import ROBOTS_PATH, is_allowed
from yakiu.sources.sportsnavi import (
    NOT_FOUND_PAGE,
    AtBat,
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
# robots.txt がないサイトは、何も断っていないと見る（RFC 9309）
NOT_FOUND = 404
# 最後の球がボールでも終わる打席
WALKS = frozenset({Kind.WALK, Kind.INTENTIONAL_WALK})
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
    _robots: str | None = None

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
        return self.fetch(path)

    def _stop_for(self, path: str, error: FetchError | PageError) -> _StopError:
        """読めなかったことを残し、この回を止める例外を返す。"""
        refused = isinstance(error, FetchError) and error.status in REFUSALS
        self._save(path, State.REFUSED if refused else State.FAILED)
        return _StopError("断られた" if refused else f"読めない。{error}", alarming=True)

    def robots(self) -> str:
        """今日の robots.txt。決まりは変わるので、これだけは毎日1回読み直す。"""
        if self._robots is not None:
            return self._robots
        known = page_of(self.database, _SOURCE, ROBOTS_PATH, since=self.today)
        if known and not known.found:
            why = "今日の robots.txt の中身が残っていない"
            raise _StopError(why)
        if known:
            self._robots = str(json.loads(known.found))
            return self._robots
        try:
            text = self._take(ROBOTS_PATH)
        except FetchError as error:
            if error.status != NOT_FOUND and error.location != NOT_FOUND_PAGE:
                raise self._stop_for(ROBOTS_PATH, error) from error
            text = ""
        self._save(ROBOTS_PATH, State.READ, text)
        self._robots = text
        return text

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

    def games(self, day: date) -> Mapping[str, str]:
        """その日の試合の番号。2球団の記号から引く。"""
        path = week_path(day)
        known = page_of(self.database, _SOURCE, path)
        if known:
            week = json.loads(known.found) if known.found else {}
        else:
            read = self._read(path, lambda html: read_week(html, day))
            week = {
                x.isoformat(): {_pair_text(pair): no for pair, no in games.items()}
                for x, games in read.items()
            }
            self._save(path, State.READ, week)
        return dict(week.get(day.isoformat(), {}))

    def at_bat(self, path: str, game: GameRecord, spot: Spot) -> Sequence[Pitch] | None:
        """1打席ぶん。NPB公式の記録と合わなければ、使わずに空を返す。"""
        known = page_of(self.database, _SOURCE, path)
        if known:
            return pitches_from(known)
        found = self._read(path, read_at_bat)
        if not _agrees(found, game, spot):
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
    groups = [(game, spots) for game in games for spots in spots_to_read(game)]
    try:
        reader.check()
        # 決勝点の打席を、全部の試合で先に読む
        for game, spots in sorted(groups, key=lambda x: len(x[1])):
            number = reader.games(game.key.game_date).get(_pair_text(pair_of(game.key)))
            if number:
                _read_group(reader, number, game, spots)
    except _StopError as error:
        reader.taken.stopped, reader.taken.alarming = str(error), error.alarming
    return reader.taken


def _read_group(reader: _Reader, number: str, game: GameRecord, spots: Sequence[Spot]) -> None:
    for spot in spots:
        pitches = reader.at_bat(at_bat_path(number, spot), game, spot)
        if pitches is None or not worth_going_on(spots, pitches):
            return


def pitches_from(page: Page) -> tuple[Pitch, ...] | None:
    """残してある1打席ぶん。使えないページなら空。"""
    if page.state is not State.READ or not page.found:
        return None
    return tuple(Pitch(**x) for x in json.loads(page.found))


def _pair_text(pair: Pair) -> str:
    return "-".join(sorted(pair))


def _agrees(found: AtBat, game: GameRecord, spot: Spot) -> bool:
    """同じ打者と投手の打席で、最後の球まであり、三振なら3球以上あるか。"""
    names = {x.player_id: x.name for x in game.batting}
    names |= {x.player_id: x.name for x in game.pitching}
    play = spot.play
    return (
        same_name(names.get(play.batter_id, ""), found.batter)
        and same_name(names.get(play.pitcher_id, ""), found.pitcher)
        and (found.finished or play.kind in WALKS)
        and (play.kind is not Kind.STRIKEOUT or len(found.pitches) >= LEAST_TO_STRIKE_OUT)
    )
