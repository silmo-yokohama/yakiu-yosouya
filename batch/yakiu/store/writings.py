# 仕様: PRC-morning, PRC-results, PRC-standings, PRC-replay, PRC-writing
# 設計: DAT-predictions, DAT-reviews, DAT-comments, DAT-kpts
"""公開した予想、答え合わせ、順位表の一言を書く、読む。"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date, datetime

from yakiu.domain.estimate import Part
from yakiu.domain.game import RosterMove, Side, Starter
from yakiu.domain.lineup import Batter
from yakiu.domain.materials import LineupRow
from yakiu.domain.odds import Chance
from yakiu.domain.scoring import Mark, Score
from yakiu.domain.source import Source
from yakiu.domain.usage import Place
from yakiu.domain.writing import Fact, Line, Reason, ResultWriting, WrittenPrediction
from yakiu.store.database import Database, transaction


@dataclass(frozen=True, slots=True)
class Prediction:
    """公開した1試合の予想。written が空なら、材料と計算だけを出した試合。"""

    game_id: str
    game_date: date
    # リーグの平均得点と、そこに足し引きした材料。全部足すと、得点の見込みになる
    base: float
    parts: tuple[Part, ...]
    chance: Chance
    # 出やすい順のスコアと、その確率（%）
    top_scores: tuple[tuple[Score, float], ...]
    # 4点差以上つく確率（%）
    big_margin: float
    includes_last_season: bool
    starters: tuple[Starter, ...]
    lineups: Mapping[Side, Sequence[Batter]]
    # lineups と同じ並びの、画面に出す成績
    batters: Mapping[Side, Sequence[LineupRow]]
    # 直近に抜けた選手と、その理由、出典
    absent: Mapping[Side, Sequence[RosterMove]]
    facts: tuple[Fact, ...]
    written: WrittenPrediction | None
    # 予想したスコアが出る確率（%）
    own_odds: float | None = None


@dataclass(frozen=True, slots=True)
class Reading:
    """採点と答え合わせに使う、試合前の読み。"""

    score: Score | None
    starters: tuple[Starter, ...]
    lineups: Mapping[Side, Sequence[Batter]]
    reasons: tuple[Reason, ...]
    # 予想に使った材料。番号は、予想の中のもの
    facts: tuple[Fact, ...]


@dataclass(frozen=True, slots=True)
class Review:
    """1試合の採点と答え合わせ。writing が空なら、採点だけ。"""

    game_id: str
    game_date: date
    mark: Mark
    writing: ResultWriting | None


@dataclass(frozen=True, slots=True)
class Told:
    """同じ日にもう出した予想。文を外した試合では、スコアが空。"""

    score: Score | None = None
    timid: bool = False


@dataclass(frozen=True, slots=True)
class Used:
    """直近に使った、理屈の名前と書き出し。"""

    theories: tuple[str, ...]
    openings: tuple[str, ...]


def _json(value: object) -> str:
    return json.dumps(value, default=_plain, ensure_ascii=False, separators=(",", ":"))


def _plain(value: object) -> object:
    # 集まりの順は動かすたびに変わるので、並べてから残す
    if isinstance(value, frozenset):
        return sorted(value)
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError


def clear_day(database: Database, here: Place, day: date) -> None:
    """その日の予想、答え合わせ、反省、一言を消す。公開しない再生でだけ使う（PRC-replay）。"""
    if here is Place.PRODUCTION:
        message = "公開した予想は消さない"
        raise PermissionError(message)
    with transaction(database) as cursor:
        cursor.execute("DELETE FROM predictions WHERE game_date = %s", (day,))
        cursor.execute("DELETE FROM reviews WHERE game_date = %s", (day,))
        cursor.execute("DELETE FROM kpts WHERE game_date = %s", (day,))
        cursor.execute("DELETE FROM league_comments WHERE comment_date = %s", (day,))


def save_prediction(database: Database, prediction: Prediction, now: datetime) -> bool:
    """公開した予想を残す。もう残っていれば書き換えず、偽を返す。"""
    written = prediction.written
    with transaction(database) as cursor:
        cursor.execute(
            "INSERT INTO predictions (game_id, game_date, published_at, home_runs, visitor_runs, "
            "theory, opening, body) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (game_id) DO NOTHING RETURNING game_id",
            (
                prediction.game_id,
                prediction.game_date,
                now.isoformat(),
                written.pick.score.home if written else None,
                written.pick.score.visitor if written else None,
                written.writing.theory if written else "",
                _opening(written.writing.sections[0].body) if written else "",
                _json(asdict(prediction)),
            ),
        )
        return len(cursor.fetchall()) == 1


def _opening(text: str) -> str:
    return text.strip().splitlines()[0]


def predicted_on(database: Database, day: date) -> Mapping[str, Told]:
    """その日の試合のうち、予想を残した試合の番号と、予想したこと。"""
    with transaction(database) as cursor:
        cursor.execute("SELECT game_id, body FROM predictions WHERE game_date = %s", (day,))
        rows = cursor.fetchall()
    written = {str(game_id): json.loads(str(body))["written"] for game_id, body in rows}
    return {
        game_id: Told(Score(**x["pick"]["score"]), timid=x["writing"]["timid"]) if x else Told()
        for game_id, x in written.items()
    }


def used_since(database: Database, first: date, until: date) -> Used:
    """first から until の日までの予想で使ったもの。新しい日から並べる。"""
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT theory, opening FROM predictions WHERE game_date >= %s AND game_date <= %s "
            "AND theory <> '' ORDER BY game_date DESC, game_id",
            (first, until),
        )
        rows = cursor.fetchall()
    return Used(tuple(str(x[0]) for x in rows), tuple(str(x[1]) for x in rows))


def reading_of(database: Database, game_id: str) -> Reading | None:
    """試合前に公開した読み。予想を残していない試合は空。"""
    with transaction(database) as cursor:
        cursor.execute("SELECT body FROM predictions WHERE game_id = %s", (game_id,))
        rows = cursor.fetchall()
    if not rows:
        return None
    body = json.loads(str(rows[0][0]))
    written = body["written"]
    return Reading(
        score=Score(**written["pick"]["score"]) if written else None,
        starters=tuple(Starter(**{**x, "side": Side(x["side"])}) for x in body["starters"]),
        lineups={Side(side): [Batter(**x) for x in rows] for side, rows in body["lineups"].items()},
        reasons=tuple(
            Reason(
                favors=Side(x["favors"]) if x["favors"] else None,
                title=x["title"],
                note=x["note"],
                sources=frozenset(Source(y) for y in x["sources"]),
            )
            for x in (written["writing"]["reasons"] if written else ())
        ),
        facts=tuple(
            Fact(x["fact_id"], x["text"], frozenset(Source(y) for y in x["sources"]))
            for x in body["facts"]
        ),
    )


def save_review(database: Database, one: Review, now: datetime) -> None:
    """採点と答え合わせの文を残す。動かし直すと、新しい方になる。"""
    writing = one.writing
    with transaction(database) as cursor:
        cursor.execute(
            "INSERT INTO reviews (game_id, game_date, published_at, mark, opening, body) "
            "VALUES (%s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (game_id) DO UPDATE SET published_at = excluded.published_at, "
            "mark = excluded.mark, opening = excluded.opening, body = excluded.body",
            (
                *(one.game_id, one.game_date, now.isoformat(), one.mark.value),
                _opening(writing.body.text) if writing else "",
                _json(asdict(writing) if writing else None),
            ),
        )


@dataclass(frozen=True, slots=True)
class Stored:
    """ページに書き出す1試合ぶん。中身は、残したときの JSON のまま。"""

    predicted_at: datetime
    prediction: str
    # 採点がまだなら空
    reviewed_at: datetime | None
    review: str | None


def stored_on(database: Database, day: date) -> Mapping[str, Stored]:
    """その日の試合の、残した予想と答え合わせ。試合の番号から引く。"""
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT p.game_id, p.published_at, p.body, r.published_at, r.body FROM predictions p "
            "LEFT JOIN reviews r ON r.game_id = p.game_id WHERE p.game_date = %s "
            "ORDER BY p.game_id",
            (day,),
        )
        rows = cursor.fetchall()
    return {
        str(x[0]): Stored(
            _time(x[1]),
            str(x[2]),
            _time(x[3]) if x[3] is not None else None,
            str(x[4]) if x[4] is not None else None,
        )
        for x in rows
    }


def _time(value: object) -> datetime:
    return value if isinstance(value, datetime) else datetime.fromisoformat(str(value))


def reviewed_since(database: Database, first: date) -> frozenset[str]:
    """答え合わせの済んだ試合の番号。"""
    with transaction(database) as cursor:
        cursor.execute("SELECT game_id FROM reviews WHERE game_date >= %s", (first,))
        return frozenset(str(row[0]) for row in cursor.fetchall())


def review_openings(database: Database, first: date, until: date) -> tuple[str, ...]:
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT opening FROM reviews WHERE game_date >= %s AND game_date <= %s "
            "AND opening <> '' ORDER BY game_date DESC, game_id",
            (first, until),
        )
        return tuple(str(row[0]) for row in cursor.fetchall())


def review_texts(database: Database, day: date) -> tuple[str, ...]:
    """その日の試合に、もう書いた答え合わせの文。"""
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT body FROM reviews WHERE game_date = %s AND opening <> '' ORDER BY game_id",
            (day,),
        )
        return tuple(json.loads(str(row[0]))["body"]["text"] for row in cursor.fetchall())


def save_comment(database: Database, league: str, day: date, line: Line) -> None:
    with transaction(database) as cursor:
        cursor.execute(
            "INSERT INTO league_comments (league, comment_date, body, sources) "
            "VALUES (%s, %s, %s, %s) ON CONFLICT (league, comment_date) DO UPDATE SET "
            "body = excluded.body, sources = excluded.sources",
            (league, day, line.text, _json(line.sources)),
        )


def comments_between(database: Database, league: str, first: date, before: date) -> tuple[str, ...]:
    """first から before の前の日までの一言。新しい日から並べる。"""
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT body FROM league_comments WHERE league = %s AND comment_date >= %s "
            "AND comment_date < %s ORDER BY comment_date DESC",
            (league, first, before),
        )
        return tuple(str(row[0]) for row in cursor.fetchall())
