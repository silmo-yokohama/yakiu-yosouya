# 仕様: PRC-stop
# 設計: DAT-games, DAT-predictions, DAT-reviews, DAT-comments
import pytest

from tests.samples import DAY, TEAMS, MemoryDatabase, home_win
from yakiu.domain.usage import Place
from yakiu.sources.npb_box import read_box
from yakiu.store.database import transaction
from yakiu.store.forget import forget_records
from yakiu.store.games import last_day, save_game

# 取得元の数字ではないもの
KEPT = {"source_switches", "ai_usage", "schema_migrations", "roster_moves"}


def test_写した記録の表が全部空になる() -> None:
    database = MemoryDatabase()
    for number in (1, 2):
        save_game(database, read_box(home_win(DAY, number), ended_on=DAY, teams=TEAMS))
    with transaction(database) as cursor:
        cursor.execute("INSERT INTO league_comments VALUES (%s, %s, '', '')", ("central", DAY))
        cursor.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        tables = {str(row[0]) for row in cursor.fetchall()} - KEPT
    forget_records(database, Place.STAGING)
    with transaction(database) as cursor:
        for table in tables:
            cursor.execute(f"SELECT COUNT(*) FROM {table}")  # noqa: S608 名前は表の一覧だけ
            assert cursor.fetchall() == [(0,)], table


def test_本番の記録は消せない() -> None:
    database = MemoryDatabase()
    save_game(database, read_box(home_win(), ended_on=DAY, teams=TEAMS))
    with pytest.raises(PermissionError):
        forget_records(database, Place.PRODUCTION)
    assert last_day(database, DAY) == DAY
