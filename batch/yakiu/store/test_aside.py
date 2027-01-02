# 仕様: PRC-replay
# 設計: DAT-aside, DAT-predictions, DAT-reviews, DAT-comments, DAT-kpts
from dataclasses import replace
from datetime import timedelta

import pytest

from tests.samples import DAY, MemoryDatabase
from yakiu.domain.scoring import Mark
from yakiu.domain.usage import Place
from yakiu.domain.writing import Line, ResultWriting
from yakiu.store.aside import TABLES, put_back, set_aside
from yakiu.store.notes import save_kpt, without_kpt
from yakiu.store.test_notes import KPT
from yakiu.store.test_writings import LINE, NOW, NPB, PREDICTION
from yakiu.store.writings import (
    Review,
    comments_between,
    predicted_on,
    reviewed_since,
    save_comment,
    save_prediction,
    save_review,
    stored_on,
)

NEXT = DAY + timedelta(days=1)
BARE = replace(PREDICTION, written=None)
REVIEW = Review("g1", DAY, Mark.MISS, ResultWriting(LINE, (), LINE, LINE, LINE))


def _whole() -> MemoryDatabase:
    """予想、答え合わせ、反省、一言のそろった日。"""
    database = MemoryDatabase()
    save_prediction(database, PREDICTION, NOW)
    save_review(database, REVIEW, NOW)
    save_kpt(database, KPT, DAY, NEXT)
    save_comment(database, "central", DAY, LINE)
    return database


def test_本番では公開した予想をよけず戻しもしない() -> None:
    database = _whole()
    for change in (set_aside, put_back):
        with pytest.raises(PermissionError):
            change(database, Place.PRODUCTION, DAY)
    assert predicted_on(database, DAY)


def test_よけるとその日だけ書き直せるようになる() -> None:
    database = _whole()
    save_prediction(database, replace(PREDICTION, game_id="g2", game_date=NEXT), NOW)
    save_review(database, replace(REVIEW, game_id="g2", game_date=NEXT), NOW)
    save_kpt(database, replace(KPT, game_id="g2"), NEXT, NEXT)
    save_comment(database, "central", NEXT, LINE)
    others = stored_on(database, NEXT)
    set_aside(database, Place.STAGING, DAY)
    assert not stored_on(database, DAY)
    assert not comments_between(database, "central", DAY, NEXT)
    # ほかの日の分は、反省も一言も、そのまま残る
    assert stored_on(database, NEXT) == others
    assert database.raw.execute("SELECT game_id FROM kpts").fetchall() == [("g2",)]
    assert comments_between(database, "central", NEXT, NEXT + timedelta(days=1)) == (LINE.text,)
    assert save_prediction(database, BARE, NOW)
    put_back(database, Place.STAGING, DAY)
    assert stored_on(database, NEXT) == others


def test_予想を書けなければ答え合わせと反省も一緒に戻す() -> None:
    database = _whole()
    before = stored_on(database, DAY)
    set_aside(database, Place.STAGING, DAY)
    save_prediction(database, BARE, NOW + timedelta(hours=1))
    assert put_back(database, Place.STAGING, DAY, ["central"]) == ["g1", "central"]
    assert stored_on(database, DAY) == before
    assert not without_kpt(database)
    assert comments_between(database, "central", DAY, NEXT) == (LINE.text,)


def test_答え合わせだけを書けなくても前の予想と一緒に戻す() -> None:
    database = _whole()
    before = stored_on(database, DAY)
    set_aside(database, Place.STAGING, DAY)
    save_prediction(database, PREDICTION, NOW + timedelta(hours=1))
    save_review(database, replace(REVIEW, writing=None), NOW)
    assert put_back(database, Place.STAGING, DAY) == ["g1"]
    assert stored_on(database, DAY) == before


def test_前にも文がなければ新しい方を残す() -> None:
    database = MemoryDatabase()
    save_prediction(database, BARE, NOW)
    set_aside(database, Place.STAGING, DAY)
    save_prediction(database, BARE, NOW + timedelta(hours=1))
    assert not put_back(database, Place.STAGING, DAY)
    assert stored_on(database, DAY)["g1"].predicted_at == NOW + timedelta(hours=1)


def test_途中で止まった日をまた最初から書き直しても前の文を失わない() -> None:
    database = _whole()
    before = stored_on(database, DAY)
    set_aside(database, Place.STAGING, DAY)
    save_prediction(database, PREDICTION, NOW + timedelta(hours=1))
    set_aside(database, Place.STAGING, DAY)
    save_prediction(database, BARE, NOW + timedelta(hours=2))
    assert put_back(database, Place.STAGING, DAY) == ["g1"]
    assert stored_on(database, DAY) == before


def test_書き直せた日をまた書き直すときは新しい方をよける() -> None:
    database = _whole()
    for text in ("2回目", "3回目"):
        set_aside(database, Place.STAGING, DAY)
        save_comment(database, "central", DAY, Line(text, NPB))
    set_aside(database, Place.STAGING, DAY)
    assert put_back(database, Place.STAGING, DAY, ["central"]) == ["central"]
    assert comments_between(database, "central", DAY, NEXT) == ("3回目",)


def test_前の答え合わせが採点だけなら予想だけを戻す() -> None:
    database = MemoryDatabase()
    save_prediction(database, PREDICTION, NOW)
    save_review(database, replace(REVIEW, writing=None), NOW)
    set_aside(database, Place.STAGING, DAY)
    save_prediction(database, BARE, NOW)
    assert put_back(database, Place.STAGING, DAY) == ["g1"]
    # 答え合わせは、もう一度書かせられる
    assert reviewed_since(database, DAY) == frozenset()


@pytest.mark.parametrize("table", TABLES)
def test_よける項目は表の項目と同じ(table: str) -> None:
    rows = MemoryDatabase().raw.execute(f"PRAGMA table_info({table})").fetchall()
    assert tuple(x[1] for x in rows) == TABLES[table]
