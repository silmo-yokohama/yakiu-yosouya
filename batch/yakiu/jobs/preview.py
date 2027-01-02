# 仕様: PRC-replay, PRC-morning, PRC-results, PRC-notes, PRC-stop, PRC-budget
# 設計: ARC-services, ARC-pages, ARC-notes, DAT-aside, DAT-stories
"""昨季の1日分の試合を書かせ、検証環境のページで見られるようにする。公開はしない。

動かすたびに1日ずつ増え、前に書かせた日は、過去の答え合わせからたどれる。
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from yakiu.domain.forecast import book_of
from yakiu.domain.teams import LEAGUE_OF, TEAMS, League
from yakiu.domain.usage import Place
from yakiu.jobs.aside import take_aside
from yakiu.jobs.awards import collect_awards
from yakiu.jobs.backfill import LAST_SEASON, CopiesOnly, Shelf, restore
from yakiu.jobs.backfill import Season as Collected
from yakiu.jobs.duels import collect_duels
from yakiu.jobs.ingest import Outcome
from yakiu.jobs.notes import receive_stories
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
from yakiu.sources.fetch import Opener, open_page
from yakiu.store.aside import put_back, set_aside
from yakiu.store.copies import ROUTINE_FILE, SITE_FILE
from yakiu.store.database import Database
from yakiu.store.games import finished_between, games_on
from yakiu.store.switches import switches_of
from yakiu.store.writings import comments_between, stored_on

# 1回の中で、新しく書き始めてよい秒数。
# 長く待つうちに返事を受け取れないことがあるので、短く切り、続きを頼んでもらう
TURN_SECONDS = 240
NOTICE = "昨季の試合で、試しに書かせた予想です。まだ公開していません"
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
    # 前の文に戻した試合とリーグ。前の回で書けなかった試合も入る。
    # 答え合わせを書けずに戻した試合では、predictions が書けたと数えた予想も、ページには出ない
    restored: tuple[str, ...] = ()


def preview(  # noqa: PLR0913 試すときの置き換えを、名前つきで渡すため
    studio: Studio,
    shelf: Shelf,
    put: Callable[[str, str], None],
    *,
    here: Place,
    wanted: date | None = None,
    more: bool = False,
    season: Collected = LAST_SEASON,
    teams: Mapping[str, str] = TEAMS,
    opener: Opener = open_page,
) -> Shown:
    """朝の予想から夜の答え合わせまでを書き、前に書いた日と一緒に画面に渡す。

    wanted は書かせる日。なければ、記録のそろった最後の日。
    more は、前の回が書き残した分だけを書く。偽なら、その日を最初から書き直す。
    書き直しで文を外した試合は、前の文があれば、それを元に戻す。
    """
    database = studio.database
    rows = restore(database, shelf, Outcome(), season, teams=teams)
    if not rows:
        message = "記録のそろった日がない"
        raise RuntimeError(message)
    # 写しのない年か、読めない年で終わる。その話が出ないだけで、予想は書ける。知らせは本番が出す
    page = CopiesOnly(shelf).page
    take_aside(lambda: collect_duels(database, page, teams=teams), lambda _why: None)
    take_aside(lambda: collect_awards(database, page), lambda _why: None)
    opening = rows[0].key.game_date
    day = _playable(database, opening, rows[-1].key.game_date, wanted)
    # その日の朝に調べた形のファイルがあれば、因縁を話に使う。取得元のページは読まない
    receive_stories(database, day, {key.game_id for key, _ in games_on(database, day)}, opener)
    whole = replay(database, day, since=opening)
    past = whole.morning.past
    # 先発が分からない試合は、記録を残せなかった試合なので選ばない
    plans = tuple(x for x in whole.morning.plans if x.starters)
    chosen = {x.key.game_id for x in plans}
    results = {x.key.game_id: x for x in whole.results if x.key.game_id in chosen}
    if studio.remaining() < SPARE_SECONDS:
        message = "記録を作り直すだけで時間を使った。もう一度動かすと、続きから始まる"
        raise TimeoutError(message)
    whole_time = studio
    studio = _one_turn(studio)
    if not more:
        set_aside(database, here, day)
    predictions = write_predictions(
        _at(studio, day, _MORNING),
        replace(whole.morning, plans=plans),
        book_of(past, LEAGUE_OF),
    )
    # 予想が戻れば、前の答え合わせも一緒に戻り、下の write_reviews は飛ばす
    restored = put_back(database, here, day)
    # 開幕の日は、前の日までの記録がないので計算できない。額のかかる一言を書かせる前に止める
    if not stored_on(database, day):
        message = "1試合も予想を残せなかった"
        raise RuntimeError(message)
    night = _at(studio, day, _NIGHT)
    reviews = write_reviews(
        _at(whole_time, day, _NIGHT),
        tuple(results.values()),
        last_try=True,
        turn=night.remaining,
    )
    restored += put_back(database, here, day)
    games = (*past, *whole.results)
    told = _comments(database, day)
    orders = {x: y for x, y in _ORDERS.items() if x not in told}
    comments = write_comments(night, games, orders, day)
    restored += put_back(database, here, day, comments.bare)
    days = sorted({x.key.game_date for x in rows})
    written = {x: y for x in days if (y := stored_on(database, x))}
    latest = max(written)
    games = finished_between(database, opening, latest + timedelta(days=1))
    finals = {x.key.game_id: x for x in games}
    shown = [
        game_of(row, stored, finals.get(row.key.game_id), datetime.combine(at, _NIGHT))
        for row in rows
        if (at := row.key.game_date) in written and (stored := written[at].get(row.key.game_id))
    ]
    switches = switches_of(database)
    put(
        SITE_FILE,
        site_text(
            notice=NOTICE,
            today=latest,
            season=Season(season.year, opening),
            games=shown,
            table=standings_of(games, _ORDERS, _comments(database, latest), latest),
            switches=switches,
        ),
    )
    put(ROUTINE_FILE, request_text(database, latest + timedelta(days=1), shown, rows, switches))
    return Shown(day, predictions, reviews, comments, tuple(restored))


def _playable(database: Database, opening: date, last: date, wanted: date | None) -> date:
    """書かせる日。先発の分かる試合のある日でなければ、始めない。"""
    games = finished_between(database, opening, last + timedelta(days=1))
    days = {x.key.game_date for x in games if x.starters()}
    if not days or (wanted and wanted not in days):
        message = "予想に使える試合がない"
        raise RuntimeError(message)
    return wanted or max(days)


def _one_turn(studio: Studio) -> Studio:
    """この回の分を使い切ったら、打ち切りの前と同じように、新しく書き始めさせない。"""
    unused = max(studio.remaining() - SPARE_SECONDS - TURN_SECONDS, 0)
    return replace(studio, remaining=lambda: studio.remaining() - unused)


def _at(studio: Studio, day: date, clock: time) -> Studio:
    return replace(studio, now=lambda: datetime.combine(day, clock))


def _comments(database: Database, day: date) -> Mapping[League, Comment]:
    found = {x: comments_between(database, x.value, day, day + timedelta(days=1)) for x in League}
    return {league: Comment(texts[0], day) for league, texts in found.items() if texts}
