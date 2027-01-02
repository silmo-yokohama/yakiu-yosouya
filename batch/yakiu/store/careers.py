# 仕様: PRC-materials
# 設計: DAT-careers
"""選手の経歴を書く、読む。"""

from collections import defaultdict
from datetime import date

from yakiu.domain.careers import Career, ClubYear
from yakiu.store.database import Database, transaction


def save_career(database: Database, career: Career) -> None:
    """1人分をまとめて残す。読み直すと、新しい方になる。"""
    with transaction(database) as cursor:
        cursor.execute("DELETE FROM career_years WHERE player_id = %s", (career.player_id,))
        cursor.execute(
            "INSERT INTO careers (player_id, draft, read_on, readable) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (player_id) DO UPDATE SET draft = excluded.draft, "
            "read_on = excluded.read_on, readable = excluded.readable",
            (career.player_id, career.draft, career.read_on, career.readable),
        )
        cursor.executemany(
            "INSERT INTO career_years (player_id, season, club) VALUES (%s, %s, %s)",
            [(career.player_id, x.season, x.club) for x in career.years],
        )


def load_careers(database: Database) -> dict[str, Career]:
    """選手の番号から引く。"""
    with transaction(database) as cursor:
        cursor.execute("SELECT player_id, draft, read_on, readable FROM careers ORDER BY player_id")
        players = [
            (str(x[0]), str(x[1]), date.fromisoformat(str(x[2])), bool(x[3]))
            for x in cursor.fetchall()
        ]
        cursor.execute(
            "SELECT player_id, season, club FROM career_years ORDER BY player_id, season, club"
        )
        years: defaultdict[str, list[ClubYear]] = defaultdict(list)
        for player_id, season, club in cursor.fetchall():
            years[str(player_id)].append(ClubYear(int(str(season)), str(club)))
    return {
        x: Career(x, draft, tuple(years[x]), day, readable) for x, draft, day, readable in players
    }
