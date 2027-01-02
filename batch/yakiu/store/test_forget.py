# 仕様: PRC-stop
# 設計: DAT-games, DAT-moves, DAT-predictions, DAT-reviews, DAT-comments, DAT-absences
# 設計: DAT-kpts, DAT-pages, DAT-aside, DAT-past, DAT-stories
from dataclasses import replace
from datetime import timedelta

import pytest

from tests.samples import DAY, TEAMS, MemoryDatabase, home_win
from yakiu.domain.game import MoveKind, RosterMove, Side, Starter
from yakiu.domain.scoring import Mark
from yakiu.domain.source import Source
from yakiu.domain.usage import Place
from yakiu.sources.npb_box import read_box
from yakiu.store.aside import set_aside
from yakiu.store.awards import save_awards
from yakiu.store.careers import save_career
from yakiu.store.database import transaction
from yakiu.store.duels import save_season
from yakiu.store.forget import forget_records
from yakiu.store.games import last_day, save_game
from yakiu.store.notes import save_absence, save_kpt, save_stories
from yakiu.store.notices import save_moves, save_starters
from yakiu.store.pages import Page, State, page_of, save_page
from yakiu.store.test_awards import AWARD
from yakiu.store.test_careers import CAREER
from yakiu.store.test_duels import LEDGER
from yakiu.store.test_notes import KPT, REASON, STORY
from yakiu.store.test_writings import LINE, NOW, PREDICTION
from yakiu.store.writings import Review, save_comment, save_prediction, save_review

# 取得元の数字ではないものと、ほかの取得元のスイッチで消すもの
KEPT = {"source_switches", "ai_usage", "schema_migrations", "source_pages"}


def _counts(database: MemoryDatabase) -> dict[str, object]:
    """残すもののほかの、全部の表の行の数。"""
    with transaction(database) as cursor:
        cursor.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        counts = {}
        for table in {str(row[0]) for row in cursor.fetchall()} - KEPT:
            cursor.execute(f"SELECT COUNT(*) FROM {table}")  # noqa: S608 名前は表の一覧だけ
            counts[table] = cursor.fetchall()[0][0]
    return counts


def test_写した記録の表が全部空になる() -> None:
    database = MemoryDatabase()
    for number in (1, 2):
        game = read_box(home_win(DAY, number), ended_on=DAY, teams=TEAMS)
        game_id = game.key.game_id
        save_game(database, game)
        save_starters(database, [Starter(game_id, Side.HOME, "見本 太郎", "1")])
        save_prediction(database, replace(PREDICTION, game_id=game_id), NOW)
        save_review(database, Review(game_id, DAY, Mark.MISS, None), NOW)
        save_kpt(database, replace(KPT, game_id=game_id), DAY, DAY)
        day = DAY + timedelta(days=number)
        save_moves(database, [RosterMove(day, "db", MoveKind.REGISTERED, "1", "見本 太郎", "投手")])
    save_comment(database, "central", DAY - timedelta(days=1), LINE)
    set_aside(database, Place.STAGING, DAY - timedelta(days=1))
    save_comment(database, "central", DAY, LINE)
    save_absence(database, REASON, DAY, DAY)
    save_season(database, LEDGER)
    save_awards(database, [AWARD])
    save_career(database, CAREER)
    save_stories(database, "g1", [STORY], DAY)
    # 空の表があると、消し忘れても気づけない
    assert all(_counts(database).values()), _counts(database)
    forget_records(database, Place.STAGING)
    assert not any(_counts(database).values()), _counts(database)


def test_読んだページの控えは残る() -> None:
    database = MemoryDatabase()
    page = Page(State.READ, "1")
    save_page(database, Source.SPORTSNAVI, "/a", DAY, page)
    forget_records(database, Place.STAGING)
    assert page_of(database, Source.SPORTSNAVI, "/a") == page


def test_本番の記録は消せない() -> None:
    database = MemoryDatabase()
    save_game(database, read_box(home_win(), ended_on=DAY, teams=TEAMS))
    with pytest.raises(PermissionError):
        forget_records(database, Place.PRODUCTION)
    assert last_day(database, DAY) == DAY
