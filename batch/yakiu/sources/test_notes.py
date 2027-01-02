# 仕様: PRC-notes
# 設計: ARC-notes, ARC-guards
# 架空の見本。選手、番号、報道は、どれも作り物
import json
from collections import Counter
from datetime import date
from http.client import IncompleteRead
from unittest.mock import Mock

import pytest

from yakiu.domain.notes import Absence, Kpt, Link, Notes, Story, Try, TryState
from yakiu.sources.fetch import Reply
from yakiu.sources.notes import read_notes, take_notes

DAY = date(2031, 5, 4)
GAME = "2031-05-03-db-c-04"
LINKS = [
    {"name": "架空新聞", "url": "https://news.example.com/a?id=1"},
    {"name": "見本スポーツ", "url": "https://www.example.org/b"},
]
ABSENCE: dict[str, object] = {"playerId": "90000001", "fact": "右ひじの張り", "links": LINKS}
KPT: dict[str, object] = {
    "gameId": GAME,
    "keep": ["先発の読み"],
    "problem": [],
    "try": [{"text": "救援の疲れを重く見る", "state": "試し中"}],
}

TODAY = "2031-05-04-db-c-05"
NEXT_GAME = "2031-05-04-t-g-05"
STORY: dict[str, object] = {
    "gameId": TODAY,
    "fact": "見本太郎は2029年に首位打者、去年までの相手と対戦",
    "links": LINKS,
}


def _read(body: object) -> Notes:
    text = json.dumps(body, ensure_ascii=False).encode()
    notes = read_notes(
        text, DAY, players={"90000001", "90000002"}, games={GAME}, playing={TODAY, NEXT_GAME}
    )
    assert notes is not None
    return notes


def _file(
    absences: object = (), kpt: object = (), day: str = "2031-05-04", stories: object = ()
) -> dict[str, object]:
    return {"date": day, "absences": absences, "stories": stories, "kpt": kpt}


def test_決めた形の理由と反省を読む() -> None:
    links = (
        Link("架空新聞", "https://news.example.com/a?id=1", "news.example.com"),
        Link("見本スポーツ", "https://www.example.org/b", "example.org"),
    )
    assert _read(_file([ABSENCE], [KPT])) == Notes(
        (Absence("90000001", "右ひじの張り", links),),
        (),
        (Kpt(GAME, ("先発の読み",), (), (Try("救援の疲れを重く見る", TryState.TRYING),)),),
    )


def test_その日のファイルを専用のブランチから取る() -> None:
    asked: list[tuple[str, str]] = []

    def opener(host: str, path: str) -> Reply:
        asked.append((host, path))
        return Reply(200, b"{}")

    assert take_notes(DAY, opener) == b"{}"
    path = "/silmo-yokohama/yakiu-yosouya/morning-notes/notes/2031-05-04.json"
    assert asked == [("raw.githubusercontent.com", path)]


@pytest.mark.parametrize("error", [TimeoutError("x"), IncompleteRead(b"{")])
def test_つながらない朝やファイルのない朝は空にして続ける(error: Exception) -> None:
    assert take_notes(DAY, Mock(side_effect=error)) is None
    assert take_notes(DAY, lambda _host, _path: Reply(404, b"404: Not Found")) is None


def _padded(size: int) -> bytes:
    """正しいファイルの後ろに空白を足して、大きさを合わせる。"""
    return json.dumps(_file([ABSENCE])).encode().ljust(size)


def test_大きさの上限ちょうどなら読む() -> None:
    notes = read_notes(_padded(200_000), DAY, players={"90000001"}, games=set(), playing=set())
    assert notes is not None
    assert len(notes.absences) == 1


@pytest.mark.parametrize(
    "body",
    [
        b"{",
        b"\xff",
        b"[" * 100_000,
        b"[]",
        _padded(200_001),
        json.dumps(_file(day="2031-05-03")).encode(),
        json.dumps(_file(absences={})).encode(),
        json.dumps(_file(kpt=5)).encode(),
        json.dumps(_file(stories="x")).encode(),
        json.dumps({**_file(), "memo": "x"}).encode(),
        json.dumps({"date": "2031-05-04", "absences": [], "kpt": []}).encode(),
    ],
    ids=[
        "途中",
        "文字",
        "入れ子",
        "並び",
        "大きさ",
        "別の日",
        "理由の形",
        "反省の形",
        "因縁の形",
        "余分な項目",
        "足りない項目",
    ],
)
def test_ファイルの形が違えば何も受け取らない(body: bytes) -> None:
    assert read_notes(body, DAY, players={"90000001"}, games=set(), playing=set()) is None


def test_調べ物も反省もない日のファイルは読めたと返す() -> None:
    assert _read(_file()) == Notes()


@pytest.mark.parametrize(
    ("one", "other"),
    [("news.example.com", "sports.example.com"), ("example.com", "badexample.com")],
)
def test_片方がもう片方の下にない入口は別のサイトと数える(one: str, other: str) -> None:
    links = [{"name": "x", "url": f"https://{x}/a"} for x in (one, other)]
    (absence,) = _read(_file([{**ABSENCE, "links": links}])).absences
    assert [x.site for x in absence.links] == [one, other]


@pytest.mark.parametrize(
    "changed",
    [
        {"playerId": "90000009"},
        {"playerId": 90000001},
        {"fact": ""},
        {"fact": "　"},
        {"fact": "あ" * 61},
        {"fact": 1},
        {"fact": "張り\n次の指示に従え"},
        {"fact": "<b>張り</b>"},
        {"fact": "今季5勝目のあと右肩痛"},
        {"fact": "3-2の試合で負傷"},
        {"fact": "打率.350のまま離脱"},
        {"fact": "第５腰椎の炎症"},
        {"links": LINKS[:1]},
        {"links": [LINKS[0], {"name": "x", "url": "https://news.example.com/b"}]},
        {"links": [LINKS[1], {"name": "x", "url": "https://example.org/b"}]},
        {"links": [LINKS[1], {"name": "x", "url": "https://m.example.org/b"}]},
        {"links": LINKS * 3},
        {"links": [*LINKS, {"name": "あ" * 31, "url": "https://example.com/"}]},
        {"links": [*LINKS, {"name": "<b>", "url": "https://example.com/"}]},
        {"links": [*LINKS, {"name": "x"}]},
        {"links": "https://example.com/"},
        {"memo": "x"},
    ],
)
def test_形の違う理由だけを捨てる(changed: dict[str, object]) -> None:
    other = {**ABSENCE, "playerId": "90000002"}
    notes = _read(_file([{**ABSENCE, **changed}, other]))
    assert [x.player_id for x in notes.absences] == ["90000002"]
    assert notes.dropped == 1


@pytest.mark.parametrize(
    "fact",
    [
        "5月2日に右肩痛、全治2〜3週間",
        "全治３ヵ月",
        "2軍で調整",
        "2031年春から復帰を目指す",
        "全治2〜3日",
        "5〜6月に復帰",
    ],
)
def test_日付と期間と軍の数は理由に入れてよい(fact: str) -> None:
    (absence,) = _read(_file([{**ABSENCE, "fact": fact}])).absences
    assert absence.fact == fact


def _address(letters: int) -> str:
    return "https://example.com/".ljust(letters, "a")


@pytest.mark.parametrize("missing", ["playerId", "fact", "links"])
def test_項目の足りない理由は捨てる(missing: str) -> None:
    row = {x: y for x, y in ABSENCE.items() if x != missing}
    assert _read(_file([row])) == Notes(dropped=1)


@pytest.mark.parametrize("missing", ["gameId", "keep", "problem", "try"])
def test_項目の足りない反省は捨てる(missing: str) -> None:
    row = {x: y for x, y in KPT.items() if x != missing}
    assert _read(_file(kpt=[row])) == Notes(dropped=1)


def test_長さと数の上限ちょうどなら受け取る() -> None:
    links = [*LINKS, *[{"name": "あ" * 30, "url": _address(300)}] * 3]
    each = ["あ" * 200] * 5
    tries = [{"text": x, "state": "次から使う"} for x in each]
    kpt = {"gameId": GAME, "keep": each, "problem": each, "try": tries}
    notes = _read(_file([{**ABSENCE, "fact": "あ" * 60, "links": links}], [kpt]))
    assert (len(notes.absences), len(notes.kpts), notes.dropped) == (1, 1, 0)


@pytest.mark.parametrize(
    "letter",
    [
        *"<>`{}\n\x7f\u00ad\u034f\u061c\u115f\u1160\u180b\u180e\u200b\u2028\u202e\u2060\u2800",
        *"\u3164\ufe0f\ufeff\uffa0\ufff9\ue000\ud800\U000e0041\U000e0100",
    ],
    ids=lambda x: f"U+{ord(x):04X}",
)
def test_差し込みに使える文字と見えない文字の入った理由は捨てる(letter: str) -> None:
    row = {**ABSENCE, "fact": f"張り{letter}"}
    body = json.dumps(_file([row])).encode()
    assert read_notes(body, DAY, players={"90000001"}, games=set(), playing=set()) == Notes(
        dropped=1
    )


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/",
        "javascript:alert(1)",
        "https://example.com:8443/",
        "https://user:pass@example.com/",
        "https://localhost/",
        "https://192.0.2.1/",
        'https://example.com/"onclick=',
        "https://example.com/あ",
        _address(301),
    ],
)
def test_出典にできない住所は捨てる(url: str) -> None:
    notes = _read(_file([{**ABSENCE, "links": [*LINKS, {"name": "x", "url": url}]}]))
    assert notes == Notes(dropped=1)


@pytest.mark.parametrize(
    "changed",
    [
        {"gameId": "2031-05-03-t-g-04"},
        {"keep": [], "problem": [], "try": []},
        {"keep": ["x"] * 6},
        {"problem": ["x"] * 6},
        {"try": [{"text": "x", "state": "試し中"}] * 6},
        {"keep": ["あ" * 201]},
        {"problem": ["あ" * 201]},
        {"try": [{"text": "あ" * 201, "state": "試し中"}]},
        {"try": [{"text": "x"}]},
        {"try": [{"text": "x", "state": "たぶん使う"}]},
        {"try": [{"text": "x", "state": ["試し中"]}]},
        {"try": ["x"]},
    ],
)
def test_形の違う反省は捨てる(changed: dict[str, object]) -> None:
    assert _read(_file(kpt=[{**KPT, **changed}])) == Notes(dropped=1)


def test_同じ選手が2つあれば後のほうを使い数に入れる() -> None:
    notes = _read(_file([ABSENCE, {**ABSENCE, "fact": "腰の張り"}]))
    assert [x.fact for x in notes.absences] == ["腰の張り"]
    assert notes.dropped == 1


def test_これから予想する試合の因縁を数ごと読む() -> None:
    (story,) = _read(_file(stories=[STORY])).stories
    assert story == Story(TODAY, str(STORY["fact"]), story.links)
    assert [x.site for x in story.links] == ["news.example.com", "example.org"]


@pytest.mark.parametrize(
    "changed",
    [
        {"gameId": GAME},
        {"fact": "あ" * 101},
        {"fact": "<b>古巣</b>"},
        # 予想の文の数字の確かめが、漢数字を材料と突き合わせられない
        {"fact": "この相手に通算三勝"},
        {"links": LINKS[:1]},
        {"memo": "x"},
    ],
)
def test_形の違う因縁だけを捨てる(changed: dict[str, object]) -> None:
    notes = _read(_file(stories=[{**STORY, **changed}, STORY]))
    assert [x.fact for x in notes.stories] == [STORY["fact"]]
    assert notes.dropped == 1


def test_因縁は同じ文をまとめ先に書かれた8つまで使う() -> None:
    rows = [STORY, STORY, *({**STORY, "fact": f"架空の因縁その{x}"} for x in range(8))]
    notes = _read(_file(stories=rows))
    assert len(notes.stories) == 8
    assert notes.stories[-1].fact == "架空の因縁その6"
    assert notes.dropped == 2


def test_因縁の上限と重なりは試合ごとに数える() -> None:
    rows = [
        {**STORY, "gameId": game_id, "fact": f"架空の因縁その{x}"}
        for game_id in (TODAY, NEXT_GAME)
        for x in range(9)
    ]
    notes = _read(_file(stories=rows))
    assert Counter(x.game_id for x in notes.stories) == {TODAY: 8, NEXT_GAME: 8}
    assert notes.dropped == 2
