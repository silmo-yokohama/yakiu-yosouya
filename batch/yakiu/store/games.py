# 仕様: PRC-replay, PRC-results
# 設計: DAT-games, DAT-batting, DAT-plays, DAT-pitching
"""試合の記録を書く、読む。"""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from yakiu.domain.game import (
    OPEN,
    BattingLine,
    Competition,
    Decision,
    GameKey,
    GameRecord,
    InningRuns,
    Kind,
    Outing,
    PitchingLine,
    PlateAppearance,
    ScheduledGame,
    Side,
    Status,
)
from yakiu.domain.season import COUNTED
from yakiu.store.database import Cursor, Database, Row, day_of, transaction

# ビジターが先に攻めるので、並びもビジターを先にする
_ORDER = {side.value: order for order, side in enumerate(Side)}

_CLEAR = (
    "DELETE FROM inning_runs WHERE game_id = %s",
    "DELETE FROM batting_lines WHERE game_id = %s",
    "DELETE FROM plate_appearances WHERE game_id = %s",
    "DELETE FROM pitching_lines WHERE game_id = %s",
)


def save_schedule(database: Database, games: Iterable[ScheduledGame]) -> None:
    """日程を入れる。結果まで残した試合の行は変えない。"""
    with transaction(database) as cursor:
        for game in games:
            key = game.key
            cursor.execute(
                "INSERT INTO games (game_id, season, game_date, home, visitor, round_no, place, "
                "start_time, status) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (game_id) DO UPDATE SET place = excluded.place, "
                "start_time = excluded.start_time WHERE games.status = %s",
                (
                    key.game_id,
                    key.game_date.year,
                    key.game_date,
                    key.home,
                    key.visitor,
                    key.round_no,
                    game.place,
                    game.start_time,
                    Status.SCHEDULED.value,
                    Status.SCHEDULED.value,
                ),
            )


def save_game(database: Database, game: GameRecord) -> None:
    """1試合の記録を、前にあった分と入れ替える。何度動かしても行は増えない。"""
    key = game.key
    with transaction(database) as cursor:
        for query in _CLEAR:
            cursor.execute(query, (key.game_id,))
        cursor.execute(
            "INSERT INTO games (game_id, season, game_date, home, visitor, round_no, place, "
            "start_time, status, competition, ended_on, home_runs, visitor_runs) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, '', %s, %s, %s, %s, %s) "
            "ON CONFLICT (game_id) DO UPDATE SET place = excluded.place, "
            "status = excluded.status, competition = excluded.competition, "
            "ended_on = excluded.ended_on, home_runs = excluded.home_runs, "
            "visitor_runs = excluded.visitor_runs",
            (
                key.game_id,
                key.game_date.year,
                key.game_date,
                key.home,
                key.visitor,
                key.round_no,
                game.place,
                game.status.value,
                game.competition.value,
                game.ended_on,
                game.home_runs,
                game.visitor_runs,
            ),
        )
        _save_lines(cursor, game)


def _save_lines(cursor: Cursor, game: GameRecord) -> None:
    game_id = game.key.game_id
    # 中身のない一覧を渡すと失敗する部品があるので、成立しなかった試合では呼ばない
    if not game.status.has_result:
        return
    cursor.executemany(
        "INSERT INTO inning_runs (game_id, side, inning, runs) VALUES (%s, %s, %s, %s)",
        [(game_id, x.side.value, x.inning, x.runs) for x in game.innings],
    )
    cursor.executemany(
        "INSERT INTO batting_lines (game_id, side, line_no, slot, player_id, name, positions, "
        "at_bats, runs, hits, rbi, steals) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        [
            (
                *(game_id, x.side.value, x.line_no, x.slot, x.player_id, x.name, x.positions),
                *(x.at_bats, x.runs, x.hits, x.rbi, x.steals),
            )
            for x in game.batting
        ],
    )
    cursor.executemany(
        "INSERT INTO plate_appearances (game_id, side, seq, inning, slot, batter_id, pitcher_id, "
        "kind, direction, rbi) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        [
            (
                *(game_id, x.side.value, x.seq, x.inning, x.slot, x.batter_id, x.pitcher_id),
                *(x.kind.value, x.direction, x.rbi),
            )
            for x in game.plays
        ],
    )
    cursor.executemany(
        "INSERT INTO pitching_lines (game_id, side, line_no, player_id, name, decision, pitches, "
        "batters, outs, hits, home_runs, walks, hit_by_pitch, strikeouts, wild_pitches, balks, "
        "runs, earned_runs) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        [
            (
                *(game_id, x.side.value, x.line_no, x.player_id, x.name, x.decision.value),
                *(x.pitches, x.batters, x.outs, x.hits, x.home_runs, x.walks, x.hit_by_pitch),
                *(x.strikeouts, x.wild_pitches, x.balks, x.runs, x.earned_runs),
            )
            for x in game.pitching
        ],
    )


def last_day(database: Database, until: date) -> date | None:
    """その日までで、日程を取ってある最後の日。"""
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT game_date FROM games WHERE game_date <= %s ORDER BY game_date DESC LIMIT 1",
            (until,),
        )
        rows = cursor.fetchall()
    return day_of(rows[0][0]) if rows else None


def unsettled(database: Database, until: date) -> Mapping[GameKey, Status]:
    """その日までの試合のうち、まだ結果を取り終えていないもの。新しい日の試合から並べる。"""
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT game_date, home, visitor, round_no, status FROM games "
            "WHERE status IN (%s, %s) AND game_date <= %s "
            "ORDER BY game_date DESC, game_id",
            (*(status.value for status in OPEN), until),
        )
        rows = cursor.fetchall()
    return {_key(row[:4]): Status(str(row[4])) for row in rows}


@dataclass(frozen=True, slots=True)
class FinalScore:
    """成立した試合の種類と得点。"""

    competition: Competition
    home_runs: int
    visitor_runs: int


def final_scores(database: Database, season: int) -> Mapping[str, FinalScore]:
    """その年の、記録を残し終えた試合。試合の番号から引く。"""
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT game_id, competition, home_runs, visitor_runs FROM games "
            "WHERE season = %s AND ended_on IS NOT NULL",
            (season,),
        )
        rows = cursor.fetchall()
    return {
        str(row[0]): FinalScore(Competition(str(row[1])), _int(row[2]), _int(row[3]))
        for row in rows
    }


def games_on(database: Database, day: date) -> tuple[tuple[GameKey, str], ...]:
    """その日の試合と球場。結果と、中止になったかどうかは返さない。"""
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT game_date, home, visitor, round_no, place FROM games "
            "WHERE game_date = %s ORDER BY game_id",
            (day,),
        )
        rows = cursor.fetchall()
    return tuple((_key(row[:4]), str(row[4])) for row in rows)


def finished_between(database: Database, first: date, before: date) -> tuple[GameRecord, ...]:
    """first から before の前の日までに終わった試合の記録。before の日に終わった試合は入れない。

    終わった日を持つのは、成立した試合だけ。続きをやった試合は、始まった日ではなく終わった日で見る。始まった日で見ると、
    過去の日を動かし直したときに、まだ出ていない結果が混ざるため。
    """
    span = (first, before)
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT game_date, home, visitor, round_no, place, status, competition, ended_on, "
            "home_runs, visitor_runs FROM games WHERE "
            "ended_on >= %s AND ended_on < %s ORDER BY game_date, game_id",
            span,
        )
        games = cursor.fetchall()
        cursor.execute(
            "SELECT t.game_id, t.side, t.inning, t.runs FROM inning_runs t "
            "JOIN games g ON g.game_id = t.game_id WHERE "
            "g.ended_on >= %s AND g.ended_on < %s",
            span,
        )
        innings = _by_game(cursor.fetchall())
        cursor.execute(
            "SELECT t.game_id, t.side, t.line_no, t.slot, t.player_id, t.name, t.positions, "
            "t.at_bats, t.runs, t.hits, t.rbi, t.steals FROM batting_lines t "
            "JOIN games g ON g.game_id = t.game_id WHERE "
            "g.ended_on >= %s AND g.ended_on < %s",
            span,
        )
        batting = _by_game(cursor.fetchall())
        cursor.execute(
            "SELECT t.game_id, t.side, t.seq, t.inning, t.slot, t.batter_id, t.pitcher_id, "
            "t.kind, t.direction, t.rbi FROM plate_appearances t "
            "JOIN games g ON g.game_id = t.game_id WHERE "
            "g.ended_on >= %s AND g.ended_on < %s",
            span,
        )
        plays = _by_game(cursor.fetchall())
        pitching = _pitching_between(cursor, span)
    records = []
    for row in games:
        key = _key(row[:4])
        records.append(
            GameRecord(
                key=key,
                competition=Competition(str(row[6])),
                place=str(row[4]),
                status=Status(str(row[5])),
                ended_on=day_of(row[7]),
                home_runs=_int(row[8]),
                visitor_runs=_int(row[9]),
                innings=tuple(
                    InningRuns(Side(str(x[1])), _int(x[2]), _int(x[3]))
                    for x in innings[key.game_id]
                ),
                batting=tuple(_batting(x) for x in batting[key.game_id]),
                plays=tuple(_play(x) for x in plays[key.game_id]),
                pitching=tuple(_pitching(x) for x in pitching[key.game_id]),
            )
        )
    return tuple(records)


def outings_in(database: Database, season: int, before: date) -> tuple[Outing, ...]:
    """その年の公式戦で、投手が投げた試合。日の順。before の日から後に終わった分は入れない。"""
    span = (date(season, 1, 1), min(before, date(season + 1, 1, 1)))
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT game_date, home, visitor, round_no, competition FROM games "
            "WHERE ended_on >= %s AND ended_on < %s ORDER BY game_date, game_id",
            span,
        )
        keys = [_key(x[:4]) for x in cursor.fetchall() if Competition(str(x[4])) in COUNTED]
        pitching = _pitching_between(cursor, span)
    return tuple(
        Outing(season, key.team_of(line.side.other), line)
        for key in keys
        for line in map(_pitching, pitching[key.game_id])
    )


def _pitching_between(cursor: Cursor, span: tuple[date, date]) -> Mapping[str, Sequence[Row]]:
    """span の初めの日から、終わりの日の前の日までに終わった試合の投手成績。試合の番号から引く。"""
    cursor.execute(
        "SELECT t.game_id, t.side, t.line_no, t.player_id, t.name, t.decision, t.pitches, "
        "t.batters, t.outs, t.hits, t.home_runs, t.walks, t.hit_by_pitch, t.strikeouts, "
        "t.wild_pitches, t.balks, t.runs, t.earned_runs FROM pitching_lines t "
        "JOIN games g ON g.game_id = t.game_id WHERE "
        "g.ended_on >= %s AND g.ended_on < %s",
        span,
    )
    return _by_game(cursor.fetchall())


def _by_game(rows: Iterable[Row]) -> Mapping[str, Sequence[Row]]:
    grouped: defaultdict[str, list[Row]] = defaultdict(list)
    # どの表も、試合、どちらのチームか、番号の順に項目を並べて読む
    for row in sorted(rows, key=lambda x: (str(x[0]), _ORDER[str(x[1])], _int(x[2]))):
        grouped[str(row[0])].append(row)
    return grouped


def _int(value: object) -> int:
    if not isinstance(value, int):
        message = "データベースの、数字のはずの項目が数字ではない"
        raise TypeError(message)
    return value


def _key(row: Row) -> GameKey:
    return GameKey(day_of(row[0]), str(row[1]), str(row[2]), _int(row[3]))


def _batting(row: Row) -> BattingLine:
    return BattingLine(
        side=Side(str(row[1])),
        line_no=_int(row[2]),
        slot=_int(row[3]),
        player_id=str(row[4]),
        name=str(row[5]),
        positions=str(row[6]),
        at_bats=_int(row[7]),
        runs=_int(row[8]),
        hits=_int(row[9]),
        rbi=_int(row[10]),
        steals=_int(row[11]),
    )


def _play(row: Row) -> PlateAppearance:
    return PlateAppearance(
        side=Side(str(row[1])),
        seq=_int(row[2]),
        inning=_int(row[3]),
        slot=_int(row[4]),
        batter_id=str(row[5]),
        pitcher_id=str(row[6]),
        kind=Kind(str(row[7])),
        direction=str(row[8]),
        rbi=_int(row[9]),
    )


def _pitching(row: Row) -> PitchingLine:
    return PitchingLine(
        side=Side(str(row[1])),
        line_no=_int(row[2]),
        player_id=str(row[3]),
        name=str(row[4]),
        decision=Decision(str(row[5])),
        pitches=_int(row[6]),
        batters=_int(row[7]),
        outs=_int(row[8]),
        hits=_int(row[9]),
        home_runs=_int(row[10]),
        walks=_int(row[11]),
        hit_by_pitch=_int(row[12]),
        strikeouts=_int(row[13]),
        wild_pitches=_int(row[14]),
        balks=_int(row[15]),
        runs=_int(row[16]),
        earned_runs=_int(row[17]),
    )
