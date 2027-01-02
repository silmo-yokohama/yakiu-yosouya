# 仕様: SCR-game
# 設計: ARC-pages
import json
from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from tests.records import batting, nine, record
from tests.samples import DAY, MemoryDatabase
from yakiu.domain.estimate import Material, Part
from yakiu.domain.game import GameRecord, InningRuns, MoveKind, RosterMove, Side, Status
from yakiu.domain.notes import Link
from yakiu.domain.writing import Fact
from yakiu.jobs.site import prediction_of, result_of
from yakiu.store.test_writings import NOW, NPB, PREDICTION
from yakiu.store.writings import Prediction, Stored, save_prediction, stored_on

AT = datetime(2031, 5, 3, 13, tzinfo=UTC)
PARTS = (
    Part(Material.TEAM, 0.4, 0.1),
    Part(Material.STARTER, -0.1, -0.2),
    Part(Material.PARK, 0.1, -0.1),
    Part(Material.ABSENCE, 0.0, 0.0),
)
GAME = record(1, "db", "c", (3, 2), lines=batting(Side.HOME, nine((1, "2"))))


def _stored(prediction: Prediction) -> Stored:
    database = MemoryDatabase()
    save_prediction(database, prediction, NOW)
    return stored_on(database, DAY)["g1"]


def _materials(**changes: object) -> list[Mapping[str, object]]:
    stored = _stored(replace(PREDICTION, **{"parts": PARTS, **changes}))  # type: ignore[arg-type]
    found = json.loads(json.dumps(prediction_of(stored.predicted_at, stored.prediction)))
    total = [sum(x["runs"][side] for x in found["materials"]) for side in ("home", "visitor")]
    assert total == pytest.approx([found["expected"]["home"], found["expected"]["visitor"]])
    return list(found["materials"])


def _after_seventh(*runs: int) -> object:
    """runs は、1回からのホームの得点。ビジターは毎回0点。"""
    innings = tuple(
        InningRuns(side, number, count if side is Side.HOME else 0)
        for number, count in enumerate(runs, 1)
        for side in Side
    )
    found = result_of(replace(GAME, innings=innings), _stored(PREDICTION), AT)
    assert found is not None
    return found["afterSeventh"]


def test_点数に入れた材料を計算と同じ呼び名で順に並べる() -> None:
    assert [(x["label"], x["kind"], x["inScore"]) for x in _materials()] == [
        ("チームの力", "base", True),
        ("先発と相手打線", "adjust", True),
        ("球場とホーム", "adjust", True),
    ]


def test_欠場の増減があれば行を足し合計を見込みに合わせる() -> None:
    last = _materials(parts=(*PARTS[:3], Part(Material.ABSENCE, -0.2, 0.0)))[-1]
    assert (last["label"], last["runs"]) == ("欠場と代わりの選手", {"home": -0.2, "visitor": 0})
    # WAR は BASEMENT の数字なので、どちらの取得元を止めても消える
    assert last["sources"] == ["npb", "basement"]


def test_抜けた選手に理由と出典を付け分からなければ空にする() -> None:
    link = Link("見本スポーツ", "https://example.com/1", "example.com")
    move = RosterMove(DAY, "db", MoveKind.REMOVED, "1", "見本 太郎", "投手", "腰の張り", (link,))
    other = replace(move, team="c", name="見本 次郎", reason="", links=())
    stored = _stored(
        replace(PREDICTION, parts=PARTS, absent={Side.HOME: (move,), Side.VISITOR: (other,)})
    )
    found = json.loads(json.dumps(prediction_of(stored.predicted_at, stored.prediction)))
    first, last = found["absences"]
    assert first == {
        "side": "home",
        "name": "見本 太郎",
        "position": "投手",
        "removedOn": DAY.isoformat(),
        "reason": "腰の張り",
        "links": [{"name": "見本スポーツ", "url": "https://example.com/1", "site": "example.com"}],
        "sources": ["npb"],
    }
    assert (last["side"], last["reason"], last["links"]) == ("visitor", None, [])


def test_抜けた選手の項目がない前の予想も読める() -> None:
    stored = _stored(replace(PREDICTION, parts=PARTS))
    body = json.loads(stored.prediction)
    del body["absent"]
    assert prediction_of(stored.predicted_at, json.dumps(body))["absences"] == []


def test_使った因縁の項目がない前の予想も読める() -> None:
    body = json.loads(_stored(replace(PREDICTION, parts=PARTS)).prediction)
    del body["written"]["writing"]["stories"]
    writing = prediction_of(AT, json.dumps(body))["writing"]
    assert isinstance(writing, dict)
    assert writing["stories"] == []


def test_理由にだけ使う材料は文があるものだけを並べる() -> None:
    fact = Fact("f2", "DeNAから見て1勝2敗", NPB, material=Material.MATCHUP)
    last = _materials(facts=(*PREDICTION.facts, fact))[3:]
    assert [(x["label"], x["lead"], x["inScore"]) for x in last] == [
        ("今季の対戦", "DeNAから見て1勝2敗", False)
    ]


@pytest.mark.parametrize("status", [Status.CANCELLED, Status.SUSPENDED])
def test_採点しない試合には結果を出さない(status: Status) -> None:
    game: GameRecord = record(1, "db", "c", None, status=status)
    assert result_of(game, _stored(PREDICTION), AT) is None


def test_答え合わせがまだなら結果を取り込んだ時刻を出す() -> None:
    stored = _stored(PREDICTION)
    found = result_of(GAME, stored, AT)
    assert found is not None
    assert (found["updatedAt"], found["writing"]) == ("2031-05-03T22:00", None)
    assert found["lineupHits"] == {"home": 1, "visitor": 0}
    later = replace(stored, reviewed_at=AT.replace(minute=30), review="null")
    again = result_of(GAME, later, AT)
    assert again is not None
    assert (again["updatedAt"], again["writing"]) == ("2031-05-03T22:30", None)


def test_おまけの一言の項目がない前の答え合わせも読める() -> None:
    line = {"text": "x", "sources": ["npb"]}
    old = {"headline": line, "points": [], "body": line, "fan_home": line, "fan_visitor": line}
    found = result_of(GAME, replace(_stored(PREDICTION), review=json.dumps(old)), AT)
    assert found is not None
    writing = found["writing"]
    assert isinstance(writing, dict)
    assert writing["extra"] is None


def test_7回を終えたときの得点は8回からの分を入れない() -> None:
    assert _after_seventh(0, 1, 0, 0, 0, 0, 1, 1) == {"home": 2, "visitor": 0}


def test_7回で終わった試合にも7回の得点がある() -> None:
    assert _after_seventh(0, 1, 0, 0, 0, 0, 1) == {"home": 2, "visitor": 0}


def test_7回まで進まなかった試合には7回の得点がない() -> None:
    assert _after_seventh(0, 1, 0, 0, 0, 1) is None
