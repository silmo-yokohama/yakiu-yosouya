# 仕様: PRC-morning, PRC-results, PRC-standings, PRC-replay, PRC-writing
# 設計: DAT-predictions, DAT-reviews, DAT-comments
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from tests.samples import DAY, MemoryDatabase
from yakiu.domain.estimate import Material, Part
from yakiu.domain.game import MoveKind, RosterMove, Side, Starter
from yakiu.domain.lineup import Batter
from yakiu.domain.notes import Link
from yakiu.domain.odds import Chance
from yakiu.domain.pick import Pick
from yakiu.domain.scoring import Mark, Score
from yakiu.domain.source import Source
from yakiu.domain.usage import Place
from yakiu.domain.writing import (
    Fact,
    Line,
    PredictionWriting,
    Reason,
    ResultWriting,
    Section,
    WrittenPrediction,
)
from yakiu.store.writings import (
    Prediction,
    Reading,
    Review,
    Told,
    Used,
    clear_day,
    comments_between,
    predicted_on,
    reading_of,
    review_openings,
    review_texts,
    reviewed_since,
    save_comment,
    save_prediction,
    save_review,
    stored_on,
    used_since,
)

NOW = datetime(2031, 5, 3, 2, tzinfo=UTC)
NPB = frozenset({Source.NPB})
LINE = Line("見本の文", NPB)
REASON = Reason(Side.HOME, "先発がええ", "防御率1.50", NPB)
STARTER = Starter("g1", Side.HOME, "見本 太郎", "1")
LINEUPS = {Side.HOME: [Batter("2", "見本 次郎", doubtful=True)], Side.VISITOR: []}
WRITTEN = WrittenPrediction(
    Pick(Score(3, 2)),
    None,
    PredictionWriting(
        theory="見本の理屈",
        teaser=LINE,
        say=LINE,
        reasons=(REASON, replace(REASON, favors=None)),
        sections=(Section("先発", "1行目\n2行目", None, NPB),),
        closing=LINE,
        risk=LINE,
        fan_home=LINE,
        fan_visitor=LINE,
        timid=True,
    ),
)
PREDICTION = Prediction(
    game_id="g1",
    game_date=DAY,
    base=3.5,
    parts=(Part(Material.TEAM, 0.4, 0.1),),
    chance=Chance(50, 41, 9),
    top_scores=((Score(3, 2), 5.9),),
    big_margin=30.5,
    includes_last_season=False,
    starters=(STARTER,),
    lineups=LINEUPS,
    batters={},
    absent={},
    facts=(Fact("f1", "防御率1.50", NPB),),
    written=WRITTEN,
)


def test_公開した予想は書き換えない() -> None:
    database = MemoryDatabase()
    other = replace(PREDICTION, written=replace(WRITTEN, pick=Pick(Score(0, 9))))
    assert save_prediction(database, PREDICTION, NOW)
    assert not save_prediction(database, other, NOW)
    assert reading_of(database, "g1") == Reading(
        Score(3, 2), (STARTER,), LINEUPS, WRITTEN.writing.reasons, PREDICTION.facts
    )
    assert predicted_on(database, DAY) == {"g1": Told(Score(3, 2), timid=True)}


def test_抜けた選手の理由と出典も予想と一緒に残る() -> None:
    database = MemoryDatabase()
    link = Link("見本スポーツ", "https://example.com/1", "example.com")
    gone = RosterMove(
        DAY, "db", MoveKind.REMOVED, "1", "見本 太郎", "投手", "右ひじの張り", (link,)
    )
    save_prediction(database, replace(PREDICTION, absent={Side.HOME: (gone,)}), NOW)
    kept = json.loads(stored_on(database, DAY)["g1"].prediction)["absent"]["home"]
    assert [(x["name"], x["reason"], x["links"]) for x in kept] == [
        (
            "見本 太郎",
            "右ひじの張り",
            [{"name": "見本スポーツ", "url": "https://example.com/1", "site": "example.com"}],
        )
    ]


def test_本番では公開した予想を消せない() -> None:
    database = MemoryDatabase()
    save_prediction(database, PREDICTION, NOW)
    with pytest.raises(PermissionError):
        clear_day(database, Place.PRODUCTION, DAY)
    assert predicted_on(database, DAY)


def test_再生ではその日の分を消してから書き直す() -> None:
    database = MemoryDatabase()
    save_prediction(database, PREDICTION, NOW)
    save_review(database, Review("g1", DAY, Mark.MISS, None), NOW)
    clear_day(database, Place.STAGING, DAY + timedelta(days=1))
    assert predicted_on(database, DAY)
    clear_day(database, Place.STAGING, DAY)
    assert reviewed_since(database, DAY) == frozenset()
    assert save_prediction(database, replace(PREDICTION, written=None), NOW)
    assert reading_of(database, "g1") == Reading(None, (STARTER,), LINEUPS, (), PREDICTION.facts)


def test_書き出すのはその日の予想で答え合わせがまだなら空になる() -> None:
    database = MemoryDatabase()
    for name, day in (("g1", DAY), ("g2", DAY), ("g3", DAY + timedelta(days=1))):
        save_prediction(database, replace(PREDICTION, game_id=name, game_date=day), NOW)
    save_review(database, Review("g1", DAY, Mark.MISS, None), NOW + timedelta(hours=11))
    found = stored_on(database, DAY)
    assert list(found) == ["g1", "g2"]
    assert found["g1"].reviewed_at == NOW + timedelta(hours=11)
    # 文を書けなかった採点は、中身のない JSON で残る
    assert found["g1"].review == "null"
    assert (found["g2"].predicted_at, found["g2"].reviewed_at, found["g2"].review) == (
        NOW,
        None,
        None,
    )


def test_文のない試合は使った理屈に数えない() -> None:
    database = MemoryDatabase()
    save_prediction(database, PREDICTION, NOW)
    save_prediction(database, replace(PREDICTION, game_id="g2", written=None), NOW)
    assert used_since(database, DAY, DAY) == Used(("見本の理屈",), ("1行目",))
    assert used_since(database, DAY + timedelta(days=1), DAY + timedelta(days=1)) == Used((), ())


def test_予想のない試合には読みもない() -> None:
    assert reading_of(MemoryDatabase(), "g1") is None


def test_答え合わせは残し直すと新しい方になる() -> None:
    database = MemoryDatabase()
    save_review(database, Review("g1", DAY, Mark.MISS, None), NOW)
    assert review_openings(database, DAY, DAY) == ()
    assert review_texts(database, DAY) == ()
    writing = ResultWriting(LINE, (), Line("すまん\n外れた", NPB), LINE, LINE)
    save_review(database, Review("g1", DAY, Mark.MISS, writing), NOW)
    assert review_openings(database, DAY, DAY) == ("すまん",)
    assert review_texts(database, DAY) == ("すまん\n外れた",)
    assert review_texts(database, DAY + timedelta(days=1)) == ()
    assert reviewed_since(database, DAY) == {"g1"}
    assert reviewed_since(database, DAY + timedelta(days=1)) == frozenset()


def test_一言はリーグごとに新しい日から読む() -> None:
    database = MemoryDatabase()
    for back, text in ((1, "前の日"), (2, "その前"), (0, "今日")):
        save_comment(database, "central", DAY - timedelta(days=back), Line(text, NPB))
    save_comment(database, "pacific", DAY - timedelta(days=1), Line("別のリーグ", NPB))
    first = DAY - timedelta(days=7)
    assert comments_between(database, "central", first, DAY) == ("前の日", "その前")
