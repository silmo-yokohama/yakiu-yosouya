# 仕様: PRC-stop
# 設計: DAT-games, DAT-moves, DAT-predictions, DAT-reviews, DAT-comments, DAT-absences
# 設計: DAT-kpts, DAT-aside, DAT-past, DAT-awards, DAT-stories, DAT-careers
"""検証環境に写した記録と、そこから作った予想や文を全部消す。本番では使わない。"""

from yakiu.domain.usage import Place
from yakiu.store.database import Database, transaction

_TABLES = (
    "inning_runs",
    "batting_lines",
    "plate_appearances",
    "pitching_lines",
    "starters",
    "predictions",
    "reviews",
    "kpts",
    # 途中で止まっても続きから消せるように、試合の行は最後にする
    "games",
)


def forget_records(database: Database, here: Place) -> None:
    """AI の額とスイッチは残す。"""
    if here is Place.PRODUCTION:
        message = "本番に集めた記録は消さない"
        raise PermissionError(message)
    with transaction(database) as cursor:
        cursor.execute("DELETE FROM league_comments")
        cursor.execute("DELETE FROM absence_reasons")
        cursor.execute("DELETE FROM pitcher_years")
        cursor.execute("DELETE FROM past_games")
        cursor.execute("DELETE FROM awards")
        cursor.execute("DELETE FROM career_years")
        cursor.execute("DELETE FROM careers")
        cursor.execute("DELETE FROM set_aside")
        cursor.execute("DELETE FROM stories")
        cursor.execute("SELECT game_id FROM games")
        games = [str(row[0]) for row in cursor.fetchall()]
        cursor.execute("SELECT DISTINCT move_date FROM roster_moves")
        days = [row[0] for row in cursor.fetchall()]
    # 1回のまとまりで消せる行の数に上限があるので、公示は1日ずつ、記録は1試合ずつ消す
    for day in days:
        with transaction(database) as cursor:
            cursor.execute("DELETE FROM roster_moves WHERE move_date = %s", (day,))
    for game_id in games:
        with transaction(database) as cursor:
            for table in _TABLES:
                cursor.execute(f"DELETE FROM {table} WHERE game_id = %s", (game_id,))  # noqa: S608 名前は上の一覧だけ
