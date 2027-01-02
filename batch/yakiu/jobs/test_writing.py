# 仕様: PRC-morning, PRC-lineup, PRC-results, PRC-standings, PRC-replay, PRC-trouble, PRC-writing
# 設計: ARC-guards, DAT-predictions, DAT-reviews, DAT-comments
"""架空の試合と架空の Claude API で、1日ぶんを書いて残すまでの流れを見る。"""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import chain, repeat

import pytest

from tests.records import OPENING, WITHOUT_DH, batting, nine, record
from tests.samples import MemoryDatabase, ScriptedClaude
from yakiu.domain.awards import Award
from yakiu.domain.duels import Ledger, PastGame
from yakiu.domain.forecast import book_of
from yakiu.domain.game import DayPlan, GameRecord, MoveKind, RosterMove, Side, Starter
from yakiu.domain.materials import Earlier
from yakiu.domain.notes import Link, Story
from yakiu.domain.scoring import Score
from yakiu.domain.source import Source
from yakiu.domain.spend import DOLLAR, MAIN_MODEL, Call, Tokens
from yakiu.domain.teams import LEAGUE_OF, League
from yakiu.domain.usage import Place
from yakiu.domain.writing import Fact
from yakiu.jobs import writing
from yakiu.jobs.replay import Morning
from yakiu.jobs.writing import (
    EXTRA_SECONDS,
    SPARE_SECONDS,
    Studio,
    write_comments,
    write_predictions,
    write_reviews,
)
from yakiu.store.spending import book_for
from yakiu.store.writings import (
    Told,
    comments_between,
    predicted_on,
    reading_of,
    reviewed_since,
    stored_on,
)
from yakiu.writer.ask import Pen

CLEAN: dict[str, object] = {"mismatches": [], "uncited": [], "fixes": []}
LINES = batting(Side.HOME, nine()) + batting(Side.VISITOR, nine())
PAST = tuple(record(x, "db", "c", (5, 3), lines=LINES) for x in range(5))
DAY = OPENING + timedelta(days=5)
RESULTS = tuple(record(5, "db", x, (1, 6), lines=LINES) for x in ("c", "t"))


def _plan(game: GameRecord, *, told: bool = True) -> DayPlan:
    game_id = game.key.game_id
    starters = (
        Starter(game_id, Side.HOME, "先発甲", "先発甲"),
        Starter(game_id, Side.VISITOR, "先発乙", "先発乙"),
    )
    return DayPlan(game.key, "見本", starters if told else ())


MORNING = Morning(DAY, (_plan(RESULTS[0]),), PAST, ())
BOOK = book_of(PAST, LEAGUE_OF)


def _cited(text: str) -> dict[str, object]:
    return {"text": text, "facts": ["f2"]}


PREDICTION: dict[str, object] = {
    "home_runs": 4,
    "visitor_runs": 3,
    "used": [],
    "basis": [],
    "reason": {"text": "", "facts": []},
    "theory": "見本の理屈",
    "teaser": _cited("先発が抑えて逃げ切るやろ。"),
    "say": _cited("4-3でいけるわ"),
    "reasons": [{"favors": "even", "title": "五分", "note": "どっちもどっち", "facts": ["f2"]}],
    "sections": [{"title": "中身", "body": "接戦やぞ", "facts": ["f2"], "figure": ""}],
    "closing": _cited("4-3で勝ち"),
    "risk": _cited("先発が崩れたら終わり"),
    "fan_home": _cited("4-3で頼む"),
    "fan_visitor": _cited("4-3は嫌や"),
    "timid": True,
}
REVIEW: dict[str, object] = {
    "headline": _cited("すまん、外した"),
    "points": [{"label": "接戦の読みは外れ", "hit": False, "facts": ["f2"]}],
    "body": _cited("外れや。1-6は草"),
    "fan_home": _cited("1-6はつらい"),
    "fan_visitor": _cited("6点取ったぞ"),
}
RUDE = {**REVIEW, "headline": _cited("外したンゴ")}


def _studio(database: MemoryDatabase, *replies: object, seconds: float = 1800) -> Studio:
    pen = Pen(ScriptedClaude(*replies).client, book_for(database, Place.STAGING, DAY))
    return Studio(database, pen, lambda: seconds, lambda: datetime(2031, 4, 6, 2, tzinfo=UTC))


def _predicted() -> MemoryDatabase:
    database = MemoryDatabase()
    write_predictions(_studio(database, PREDICTION, CLEAN), MORNING, BOOK)
    return database


def test_予想を書いて残しもう一度動かすと飛ばす() -> None:
    database = MemoryDatabase()
    done = write_predictions(_studio(database, PREDICTION, CLEAN), MORNING, BOOK)
    game_id = RESULTS[0].key.game_id
    assert done.written == [game_id]
    assert predicted_on(database, DAY) == {game_id: Told(Score(4, 3), timid=True)}
    # 返事を用意していないので、AI を呼べば失敗する
    assert not write_predictions(_studio(database), MORNING, BOOK).written


def test_前の年までの対戦成績と表彰を予想の材料に渡す() -> None:
    claude = ScriptedClaude(PREDICTION, CLEAN)
    pen = Pen(claude.client, book_for(database := MemoryDatabase(), Place.STAGING, DAY))
    old = DAY - timedelta(days=300)
    ledger = Ledger((PastGame("g", old, "db", "c", "見本", 2, 1),))
    earlier = Earlier(ledger, (Award(DAY.year - 1, "先発甲", "最多勝利投手賞"),))
    write_predictions(replace(_studio(database), pen=pen), replace(MORNING, earlier=earlier), BOOK)
    assert "前の年までの広島との対戦成績" in str(claude.calls[0])
    assert "先発甲の表彰歴" in str(claude.calls[0])


def test_2試合目には同じ日に使った理屈と振った数を渡す() -> None:
    database = _predicted()
    claude = ScriptedClaude({**PREDICTION, "theory": "別の理屈"}, CLEAN)
    studio = _studio(database)
    studio = replace(studio, pen=replace(studio.pen, client=claude.client))
    both = replace(MORNING, plans=tuple(_plan(x) for x in RESULTS), past=(*PAST, *_others()))
    write_predictions(studio, both, book_of(both.past, LEAGUE_OF))
    sent = str(claude.calls[0]["messages"])
    assert "見本の理屈" in sent
    assert "4点差以上の予想: 今日の2試合での目安は0.7試合、ここまでに0試合" in sent
    assert "今日はもう使ったので" in sent


def _others() -> tuple[GameRecord, ...]:
    return tuple(record(x, "db", "t", (5, 3), lines=LINES) for x in range(5))


def test_AIが使えない試合は材料と計算だけを残す() -> None:
    database = MemoryDatabase()
    done = write_predictions(_studio(database, TimeoutError("x")), MORNING, BOOK)
    game_id = RESULTS[0].key.game_id
    assert list(done.bare) == [game_id]
    found = reading_of(database, game_id)
    assert found
    assert found.score is None
    assert len(found.lineups[Side.HOME]) == 9


def test_指名打者のない試合ではスタメンを8人ずつ予測する() -> None:
    database = MemoryDatabase()
    past = tuple(record(x, "db", "c", (5, 3), lines=LINES, opening=WITHOUT_DH) for x in range(5))
    today = record(5, "db", "c", (1, 6), lines=LINES, opening=WITHOUT_DH)
    morning = Morning(today.key.game_date, (_plan(today),), past, ())
    write_predictions(_studio(database, TimeoutError("x")), morning, book_of(past, LEAGUE_OF))
    found = reading_of(database, today.key.game_id)
    assert found
    assert [len(x) for x in found.lineups.values()] == [8, 8]


def test_朝の公示で抜けた選手を予想と一緒に残す() -> None:
    database = MemoryDatabase()
    day = DAY - timedelta(days=2)
    moves = tuple(
        RosterMove(day, team, MoveKind.REMOVED, name, name, "投手", reason)
        for team, name, reason in (("db", "抜けた甲", "右ひじの張り"), ("c", "抜けた乙", ""))
    )
    write_predictions(_studio(database, TimeoutError("x")), replace(MORNING, moves=moves), BOOK)
    kept = json.loads(stored_on(database, DAY)[RESULTS[0].key.game_id].prediction)["absent"]
    assert {side: [(x["name"], x["reason"]) for x in rows] for side, rows in kept.items()} == {
        "home": [("抜けた甲", "右ひじの張り")],
        "visitor": [("抜けた乙", "")],
    }


def test_予告先発が出ていない試合と時間の足りない試合は残さない() -> None:
    database = MemoryDatabase()
    waiting = replace(MORNING, plans=(_plan(RESULTS[0], told=False),))
    assert write_predictions(_studio(database), waiting, BOOK).skipped
    short = _studio(database, seconds=SPARE_SECONDS - 1)
    assert write_predictions(short, MORNING, BOOK).left
    assert not predicted_on(database, DAY)


def test_答え合わせを書いて残しもう一度動かすと飛ばす() -> None:
    database = _predicted()
    done = write_reviews(_studio(database, REVIEW, CLEAN), RESULTS, last_try=False)
    assert done.written == [RESULTS[0].key.game_id]
    # 予想を残していない試合は採点しない
    assert done.skipped == [RESULTS[1].key.game_id]
    assert not write_reviews(_studio(database), RESULTS[:1], last_try=False).written


def test_同じ日の次の答え合わせにはもう書いた文を見せる() -> None:
    database = _predicted()
    both = replace(MORNING, plans=tuple(_plan(x) for x in RESULTS), past=(*PAST, *_others()))
    again = _studio(database, {**PREDICTION, "theory": "別の理屈"}, CLEAN)
    write_predictions(again, both, book_of(both.past, LEAGUE_OF))
    claude = ScriptedClaude(REVIEW, CLEAN, REVIEW, CLEAN)
    studio = _studio(database)
    studio = replace(studio, pen=replace(studio.pen, client=claude.client))
    assert len(write_reviews(studio, RESULTS, last_try=False).written) == 2
    first, second = (str(claude.calls[x]["messages"]) for x in (0, 2))
    assert "今日もう書いた答え合わせ" not in first
    # 書き出しの1行だけでなく、文の終わりまで見せる
    assert "1-6は草" in second.split("今日もう書いた答え合わせ")[1]


PITCHES = (Fact("f1", "最後の球はフォーク、138km", frozenset({Source.SPORTSNAVI})),)
EXTRA = {"extra": {"text": "138kmやぞ", "facts": ["f1"]}}
WRONG_EXTRA = {"extra": {"text": "150kmやぞ", "facts": ["f1"]}}


@pytest.mark.parametrize(
    ("replies", "seconds", "shown"),
    [
        ((EXTRA, CLEAN), 1800, "138kmやぞ"),
        # 一言だけが確かめを通らないか、AI が使えないか、時間が足りない
        ((WRONG_EXTRA, WRONG_EXTRA), 1800, None),
        ((TimeoutError("x"),), 1800, None),
        # 頼めば書ける返事を置いておき、頼まないことを見る
        ((EXTRA, CLEAN), EXTRA_SECONDS - 1, None),
        ((EXTRA, CLEAN), EXTRA_SECONDS, "138kmやぞ"),
    ],
)
def test_おまけの一言が書けなくても答え合わせは残す(
    monkeypatch: pytest.MonkeyPatch, replies: tuple[object, ...], seconds: float, shown: str | None
) -> None:
    monkeypatch.setattr(writing, "extras_of", lambda *_: PITCHES)
    database = _predicted()
    left = chain([1800], repeat(seconds))
    studio = replace(_studio(database, REVIEW, CLEAN, *replies), remaining=lambda: next(left))
    done = write_reviews(studio, RESULTS[:1], last_try=False)
    assert (len(done.written), done.bare) == (1, {})
    review = json.loads(stored_on(database, DAY)[RESULTS[0].key.game_id].review or "")
    assert review["body"]["text"] == "外れや\n1-6は草"
    assert (review["extra"] and review["extra"]["text"]) == shown


def test_おまけの一言の途中で打ち切られても答え合わせは残る(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def cut(*_: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(writing, "extras_of", cut)
    database = _predicted()
    with pytest.raises(KeyboardInterrupt):
        write_reviews(_studio(database, REVIEW, CLEAN), RESULTS[:1], last_try=False)
    assert reviewed_since(database, DAY) == {RESULTS[0].key.game_id}


def test_書けない答え合わせは次の回に回し最後の回なら採点だけを残す() -> None:
    database = _predicted()
    one = RESULTS[:1]
    assert write_reviews(_studio(database, RUDE, RUDE, RUDE), one, last_try=False).left
    assert not reviewed_since(database, DAY)
    assert write_reviews(_studio(database, RUDE, RUDE, RUDE), one, last_try=True).bare
    assert reviewed_since(database, DAY) == {one[0].key.game_id}


def test_最後の回で時間が足りなければ採点だけを残す() -> None:
    database = _predicted()
    short = _studio(database, seconds=SPARE_SECONDS - 1)
    assert write_reviews(short, RESULTS[:1], last_try=False).left
    assert not reviewed_since(database, DAY)
    assert write_reviews(short, RESULTS[:1], last_try=True).bare
    assert reviewed_since(database, DAY)


def test_回の途中で時間が来たら残りの試合を採点だけにせず次へ回す() -> None:
    database = MemoryDatabase()
    both = replace(MORNING, plans=tuple(_plan(x) for x in RESULTS), past=(*PAST, *_others()))
    second_one = {**PREDICTION, "theory": "別の理屈", "timid": False}
    studio = _studio(database, PREDICTION, CLEAN, second_one, CLEAN)
    write_predictions(studio, both, book_of(both.past, LEAGUE_OF))
    first, second = (x.key.game_id for x in RESULTS)
    clock = iter([SPARE_SECONDS, SPARE_SECONDS - 1])
    studio = _studio(database, REVIEW, CLEAN)
    done = write_reviews(studio, RESULTS, last_try=True, turn=lambda: next(clock))
    assert (done.written, done.left, done.bare) == ([first], [second], {})
    assert reviewed_since(database, DAY) == {first}


def test_額の線に届いた日は待たずに採点だけを残す() -> None:
    database = _predicted()
    studio = _studio(database)
    studio.pen.ledger.record(Call("x", "予想", MAIN_MODEL, Tokens(0, 0, 0, 0), 10 * DOLLAR))
    assert write_reviews(studio, RESULTS[:1], last_try=False).bare
    assert reviewed_since(database, DAY)


def test_一言はリーグごとに残し書けないリーグは前の日の分のまま() -> None:
    database = MemoryDatabase()
    orders = {
        league: [team for team, where in LEAGUE_OF.items() if where is league] for league in League
    }
    line = {"comment": {"text": "DeNA、5勝0敗は草", "facts": ["f1"]}}
    studio = _studio(database, line, CLEAN, TimeoutError("x"))
    done = write_comments(studio, PAST, orders, DAY)
    assert (done.written, list(done.bare)) == (["central"], ["pacific"])
    later = DAY + timedelta(days=1)
    assert comments_between(database, "central", DAY, later) == ("DeNA、5勝0敗は草",)
    assert not comments_between(database, "pacific", DAY, later)


def test_一言は渡したリーグの分だけを書く() -> None:
    database = MemoryDatabase()
    order = [team for team, where in LEAGUE_OF.items() if where is League.CENTRAL]
    line = {"comment": {"text": "DeNA、5勝0敗は草", "facts": ["f1"]}}
    done = write_comments(_studio(database, line, CLEAN), PAST, {League.CENTRAL: order}, DAY)
    assert (done.written, done.bare, done.left) == (["central"], {}, [])
    done = write_comments(_studio(database), PAST, {}, DAY)
    assert (done.written, done.bare, done.left) == ([], {}, [])


def test_調べた因縁は予想のその試合だけに渡す() -> None:
    database = MemoryDatabase()
    game_id = RESULTS[0].key.game_id
    link = Link("架空新聞", "https://example.com/a", "example.com")
    stories = (Story(game_id, "先発甲は古巣との対決", (link,)), Story("別", "よその話", (link,)))
    claude = ScriptedClaude(PREDICTION, CLEAN, REVIEW, CLEAN)
    studio = _studio(database)
    studio = replace(studio, pen=replace(studio.pen, client=claude.client))
    write_predictions(studio, replace(MORNING, stories=stories), BOOK)
    write_reviews(studio, RESULTS[:1], last_try=False)
    sent, later = (str(claude.calls[x]["messages"]) for x in (0, 2))
    assert "因縁: 先発甲は古巣との対決" in sent
    assert "よその話" not in sent
    assert "因縁" not in later
    facts = json.loads(stored_on(database, DAY)[game_id].prediction)["facts"]
    assert [x["links"] for x in facts if x["links"]] == [
        [{"name": "架空新聞", "url": "https://example.com/a", "site": "example.com"}]
    ]
