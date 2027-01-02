# 仕様: PRC-morning, PRC-lineup, PRC-results, PRC-standings, PRC-replay, PRC-trouble, PRC-writing
# 設計: ARC-guards, DAT-predictions, DAT-reviews, DAT-comments
"""1日ぶんの予想、答え合わせ、順位表の一言を、材料から書かせて残す。"""

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta

from yakiu.domain.dh import fielders_of
from yakiu.domain.extras import extras_of
from yakiu.domain.forecast import Book, forecast
from yakiu.domain.game import DayPlan, GameKey, GameRecord, Side
from yakiu.domain.league import league_facts
from yakiu.domain.lineup import Batter, predict_lineup
from yakiu.domain.lineup import Matchup as Pairing
from yakiu.domain.materials import (
    absent_of,
    day_text,
    lineup_rows,
    materials_of,
    renumbered,
    story_facts,
)
from yakiu.domain.odds import BIG_MARGIN, ScoreOdds
from yakiu.domain.pick import MANY_RUNS, Swing, swing_guide, swings_of
from yakiu.domain.recap import recap_of
from yakiu.domain.scoring import grade, score_of
from yakiu.domain.teams import LEAGUE_NAMES, LEAGUE_OF, SHORT_NAMES, League
from yakiu.jobs.pitches import known_pitches
from yakiu.jobs.replay import Morning
from yakiu.store.database import Database
from yakiu.store.writings import (
    Prediction,
    Review,
    Told,
    comments_between,
    predicted_on,
    reading_of,
    review_openings,
    review_texts,
    reviewed_since,
    save_comment,
    save_prediction,
    save_review,
    used_since,
)
from yakiu.writer.ask import NoWritingError, Pen, StoppedWritingError
from yakiu.writer.compose import (
    CommentBrief,
    ExtraBrief,
    Matchup,
    PredictionBrief,
    ResultBrief,
    Today,
    comment,
    extra,
    predict,
    review,
)

# 1試合の途中で Lambda に打ち切られないように、始める前に残しておく秒数。
# ふつうは2分ほどとみた仮の長さ。返事の遅れと書き直しが全部重なると足りない。費用の検証で測って直す
SPARE_SECONDS = 600
# おまけの一言を始める前に残しておく秒数。続きの仕事の時間を使い切らないため。仮の長さ
EXTRA_SECONDS = 300
# 同じ理屈や書き出し、同じ一言を避ける期間（一言は PRC-standings）
MEMORY = timedelta(days=7)

_SWING_NAMES = {
    Swing.SHUTOUT: "どちらかが0点",
    Swing.MANY_RUNS: f"どちらかが{MANY_RUNS}点以上",
    Swing.BIG_MARGIN: f"{BIG_MARGIN}点差以上",
}


@dataclass(frozen=True, slots=True)
class Studio:
    """文を書いて残すのに使うもの。"""

    database: Database
    pen: Pen
    # 打ち切られるまでの秒数
    remaining: Callable[[], float]
    now: Callable[[], datetime]


@dataclass(slots=True)
class Done:
    """書いた数。番号と理由だけを持ち、文の中身は持たない。"""

    written: list[str] = field(default_factory=list)
    # 文を外し、材料と計算か、採点だけを出した試合と、その理由
    bare: dict[str, str] = field(default_factory=dict)
    # 先発が分からないか、計算できない試合
    skipped: list[str] = field(default_factory=list)
    # 時間が足りず、次の回に回した試合
    left: list[str] = field(default_factory=list)


def _matchup(key: GameKey, place: str) -> Matchup:
    return Matchup(day_text(key.game_date), SHORT_NAMES[key.home], SHORT_NAMES[key.visitor], place)


def write_predictions(studio: Studio, morning: Morning, book: Book) -> Done:
    """その日の試合を1つずつ書いて残す。もう残した試合は飛ばす。"""
    done = Done()
    known = predicted_on(studio.database, morning.day)
    told = list(known.values())
    for plan in morning.plans:
        game_id = plan.key.game_id
        if game_id in known:
            continue
        if studio.remaining() < SPARE_SECONDS:
            done.left.append(game_id)
            continue
        found = _prepare(plan, morning, book)
        if found is None:
            done.skipped.append(game_id)
            continue
        prediction, brief, odds = found
        used = used_since(studio.database, morning.day - MEMORY, morning.day)
        today = Today(_notes(len(morning.plans), told), used.theories, used.openings)
        written = None
        try:
            written = predict(studio.pen, replace(brief, today=today))
        except NoWritingError as error:
            done.bare[game_id] = str(error)
        if written:
            told.append(Told(written.pick.score, timid=written.writing.timid))
            done.written.append(game_id)
        own = odds.percent_of(written.pick.score) if written else None
        prediction = replace(prediction, written=written, own_odds=own)
        save_prediction(studio.database, prediction, studio.now())
    return done


def _prepare(
    plan: DayPlan, morning: Morning, book: Book
) -> tuple[Prediction, PredictionBrief, ScoreOdds] | None:
    """1試合の計算と材料。計算できない試合は空。"""
    found = forecast(plan, book)
    if found is None:
        return None
    lineups = _lineups(plan, morning)
    materials = materials_of(
        plan, morning.past, morning.moves, found, lineups, earlier=morning.earlier
    )
    told = (x for x in morning.stories if x.game_id == plan.key.game_id)
    facts = renumbered((*materials.facts, *story_facts(told)))
    prediction = Prediction(
        game_id=plan.key.game_id,
        game_date=plan.key.game_date,
        base=found.estimate.base,
        parts=found.estimate.parts,
        chance=found.odds.chance,
        top_scores=found.odds.top(),
        big_margin=found.odds.big_margin,
        includes_last_season=found.includes_last_season,
        starters=plan.starters,
        lineups=lineups,
        batters=lineup_rows(plan, lineups, morning.past),
        absent=absent_of(plan, morning.moves),
        facts=facts,
        written=None,
    )
    brief = PredictionBrief(
        _matchup(plan.key, plan.place), found.odds.chance, facts, materials.edges
    )
    return prediction, brief, found.odds


def _lineups(plan: DayPlan, morning: Morning) -> Mapping[Side, Sequence[Batter]]:
    starters = {x.side: x.player_id or "" for x in plan.starters}
    return {
        side: predict_lineup(
            Pairing(plan.key.team_of(side), starters.get(side, ""), starters.get(side.other, "")),
            morning.past,
            moves=morning.moves,
            size=fielders_of(plan.key, LEAGUE_OF),
        )
        for side in Side
    }


def _notes(games: int, told: Sequence[Told]) -> str:
    """スコアの振り方の目安、その日にもう振った数、弱音を使ったか。"""
    counts = Counter(swing for x in told if x.score for swing in swings_of(x.score))
    timid = (
        "もう使ったので、この試合では使わない" if any(x.timid for x in told) else "まだ使っていない"
    )
    return "\n".join(
        [
            f"- {_SWING_NAMES[swing]}の予想: 今日の{games}試合での目安は{rate:.1f}試合、"
            f"ここまでに{counts[swing]}試合"
            for swing, rate in swing_guide(games).items()
        ]
        + [f"- 強がったあとの弱音: 今日は{timid}"]
    )


def write_reviews(
    studio: Studio,
    results: Sequence[GameRecord],
    *,
    last_try: bool,
    turn: Callable[[], float] | None = None,
) -> Done:
    """終わった試合の採点と答え合わせを書いて残す。

    文を書けない試合は次の回に回し、last_try の回でも書けなければ採点だけを残す（PRC-results）。
    turn は、続きをすぐ頼める回の残り秒数。足りなければ、last_try でも採点だけにせず、次の回に回す。
    """
    done = Done()
    if not results:
        return done
    first = min(x.key.game_date for x in results)
    known = reviewed_since(studio.database, first)
    for game in results:
        game_id = game.key.game_id
        if game_id in known:
            continue
        reading, actual = reading_of(studio.database, game_id), score_of(game)
        mark = grade(reading.score, game) if reading and reading.score else None
        if reading is None or reading.score is None or actual is None or mark is None:
            # 予想を出していない試合は、採点しない
            done.skipped.append(game_id)
            continue
        day = game.key.game_date
        short = studio.remaining() < SPARE_SECONDS
        if (short and not last_try) or (turn and turn() < SPARE_SECONDS):
            done.left.append(game_id)
            continue
        if short:
            # 採点に AI は要らない。次の回がないので、採点だけでも出す
            done.bare[game_id] = "時間が足りない"
            save_review(studio.database, Review(game_id, day, mark, None), studio.now())
            continue
        brief = ResultBrief(
            _matchup(game.key, game.place),
            reading.score,
            actual,
            mark,
            recap_of(
                game,
                DayPlan(game.key, game.place, reading.starters),
                reading.lineups,
                reading.reasons,
                reading.facts,
            ),
            review_openings(studio.database, day - MEMORY, day),
            review_texts(studio.database, day),
        )
        try:
            writing = review(studio.pen, brief)
        except NoWritingError as error:
            # 額の線に届いたときは、次の回でも書けない
            if not last_try and not isinstance(error, StoppedWritingError):
                done.left.append(game_id)
                continue
            writing = None
            done.bare[game_id] = str(error)
        else:
            done.written.append(game_id)
        one = Review(game_id, day, mark, writing)
        save_review(studio.database, one, studio.now())
        # 一言の途中で打ち切られても、書けた答え合わせが残るように、先に残してから頼む
        _add_extra(studio, game, one)
    return done


def _add_extra(studio: Studio, game: GameRecord, one: Review) -> None:
    """残した答え合わせに、おまけの一言を足す。材料か時間がないか、書けなければ何もしない。"""
    facts = extras_of(game, known_pitches(studio.database, game)) if one.writing else ()
    if not one.writing or not facts or studio.remaining() < EXTRA_SECONDS:
        return
    brief = ExtraBrief(_matchup(game.key, game.place), facts, one.writing.body.text)
    try:
        line = extra(studio.pen, brief)
    except NoWritingError:
        return
    whole = replace(one, writing=replace(one.writing, extra=line))
    save_review(studio.database, whole, studio.now())


def write_comments(
    studio: Studio,
    games: Sequence[GameRecord],
    last_orders: Mapping[League, Sequence[str]],
    day: date,
) -> Done:
    """last_orders のリーグの一言を書いて残す。書けなければ前の日の分が残る（PRC-standings）。"""
    done = Done()
    for league, last_order in last_orders.items():
        if studio.remaining() < SPARE_SECONDS:
            done.left.append(league.value)
            continue
        facts = league_facts(games, last_order, league, day)
        recent = comments_between(studio.database, league.value, day - MEMORY, day)
        try:
            line = comment(studio.pen, CommentBrief(LEAGUE_NAMES[league], facts, recent))
        except NoWritingError as error:
            done.bare[league.value] = str(error)
            continue
        save_comment(studio.database, league.value, day, line)
        done.written.append(league.value)
    return done
