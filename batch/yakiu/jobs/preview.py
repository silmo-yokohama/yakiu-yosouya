# 仕様: PRC-replay, PRC-morning, PRC-results, PRC-notes, PRC-stop, PRC-budget
# 設計: ARC-services, ARC-pages
"""昨季の数試合を書かせ、検証環境のページで見られるようにする。公開はしない。"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from yakiu.domain.forecast import book_of
from yakiu.domain.source import Source
from yakiu.domain.teams import LEAGUE_OF, TEAMS, League
from yakiu.domain.usage import Place
from yakiu.jobs.backfill import LAST_SEASON, Shelf, restore
from yakiu.jobs.backfill import Season as Collected
from yakiu.jobs.ingest import Outcome
from yakiu.jobs.replay import replay
from yakiu.jobs.routine import request_text
from yakiu.jobs.site import Comment, Season, game_of, site_text, standings_of
from yakiu.jobs.writing import (
    SPARE_SECONDS,
    Done,
    Studio,
    write_comments,
    write_predictions,
    write_reviews,
)
from yakiu.store.copies import ROUTINE_FILE, SITE_FILE
from yakiu.store.database import Database
from yakiu.store.games import finished_between
from yakiu.store.switches import is_enabled
from yakiu.store.writings import clear_day, comments_between, stored_on

NOTICE = "昨季の試合で、試しに書かせた予想です。まだ公開していません"
GAMES = 3
# 毎日の更新の時刻。その日に動いていれば、この時刻に出た
_MORNING = time(11, tzinfo=ZoneInfo("Asia/Tokyo"))
_NIGHT = time(22, tzinfo=ZoneInfo("Asia/Tokyo"))
# 前の年の順位は、ほかの決まりで分けられないときにしか使わない。試すだけなので、決まった順で代える
_ORDERS = {league: [x for x, y in LEAGUE_OF.items() if y is league] for league in League}


@dataclass(frozen=True, slots=True)
class Shown:
    """試した結果。文の中身は持たない。"""

    day: date
    predictions: Done
    reviews: Done
    comments: Done


def preview(  # noqa: PLR0913 試すときの置き換えを、名前つきで渡すため
    studio: Studio,
    shelf: Shelf,
    put: Callable[[str, str], None],
    *,
    here: Place,
    season: Collected = LAST_SEASON,
    teams: Mapping[str, str] = TEAMS,
) -> Shown:
    """記録のそろった最後の日を選び、朝の予想から夜の答え合わせまでを書いて、画面に渡す。"""
    database = studio.database
    rows = restore(database, shelf, Outcome(), season, teams=teams)
    if not rows:
        message = "記録のそろった日がない"
        raise RuntimeError(message)
    opening = rows[0].key.game_date
    day = _last_day(database, opening, rows[-1].key.game_date)
    whole = replay(database, day, since=opening)
    past = whole.morning.past
    # 先発が分からない試合は、記録を残せなかった試合なので選ばない
    plans = tuple(x for x in whole.morning.plans if x.starters)[:GAMES]
    chosen = {x.key.game_id for x in plans}
    results = {x.key.game_id: x for x in whole.results if x.key.game_id in chosen}
    if studio.remaining() < SPARE_SECONDS:
        message = "記録を作り直すだけで時間を使った。もう一度動かすと、続きから始まる"
        raise TimeoutError(message)
    clear_day(database, here, day)
    predictions = write_predictions(
        _at(studio, day, _MORNING),
        replace(whole.morning, plans=plans),
        book_of(past, LEAGUE_OF),
    )
    night = _at(studio, day, _NIGHT)
    reviews = write_reviews(night, tuple(results.values()), last_try=True)
    games = (*past, *whole.results)
    comments = write_comments(night, games, _ORDERS, day)
    stored = stored_on(database, day)
    if not stored:
        message = "1試合も予想を残せなかった"
        raise RuntimeError(message)
    shown = [
        game_of(row, stored[row.key.game_id], results.get(row.key.game_id), night.now())
        for row in rows
        if row.key.game_id in stored
    ]
    put(
        SITE_FILE,
        site_text(
            notice=NOTICE,
            today=day,
            season=Season(season.year, opening),
            games=shown,
            table=standings_of(games, _ORDERS, _comments(database, day), day),
            switches={x: is_enabled(database, x) for x in Source},
        ),
    )
    put(ROUTINE_FILE, request_text(database, day + timedelta(days=1), shown))
    return Shown(day, predictions, reviews, comments)


def _last_day(database: Database, opening: date, last: date) -> date:
    """先発の分かる試合のある、最後の日。"""
    games = finished_between(database, opening, last + timedelta(days=1))
    days = [x.key.game_date for x in games if x.starters()]
    if not days:
        message = "予想に使える試合がない"
        raise RuntimeError(message)
    return max(days)


def _at(studio: Studio, day: date, clock: time) -> Studio:
    return replace(studio, now=lambda: datetime.combine(day, clock))


def _comments(database: Database, day: date) -> Mapping[League, Comment]:
    found = {x: comments_between(database, x.value, day, day + timedelta(days=1)) for x in League}
    return {league: Comment(texts[0], day) for league, texts in found.items() if texts}
