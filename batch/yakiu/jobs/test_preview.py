# 仕様: PRC-replay, PRC-morning, PRC-results, PRC-notes, PRC-stop
# 設計: ARC-pages, ARC-notes, DAT-predictions, DAT-reviews, DAT-comments, DAT-aside
"""架空の写しと架空の Claude API で、画面に渡すデータができるまでを見る。"""

import json
from collections.abc import Iterator, Mapping
from datetime import UTC, date, datetime, timedelta
from itertools import chain, repeat
from pathlib import Path

import pytest

from tests.samples import DAY, TEAMS, MemoryDatabase, ScriptedClaude, home_win, schedule_html
from tests.samples import schedule_row as row
from yakiu.domain.game import MoveKind, RosterMove
from yakiu.domain.notes import Absence, Link
from yakiu.domain.source import Source
from yakiu.domain.usage import Place
from yakiu.jobs.awards import AWARD_YEARS
from yakiu.jobs.backfill import Season
from yakiu.jobs.duels import YEARS
from yakiu.jobs.ingest import StoppedError
from yakiu.jobs.preview import NOTICE, Shown, preview
from yakiu.jobs.test_writing import CLEAN, PREDICTION
from yakiu.jobs.writing import Studio
from yakiu.sources.fetch import NPB_HOST, Reply
from yakiu.sources.npb_awards import awards_path
from yakiu.sources.npb_schedule import schedule_path
from yakiu.sources.sportsnavi import week_path
from yakiu.store.copies import ROUTINE_FILE, SITE_FILE
from yakiu.store.notes import save_absence
from yakiu.store.notices import save_moves
from yakiu.store.pages import Page, State, save_page
from yakiu.store.spending import book_for
from yakiu.store.switches import set_enabled
from yakiu.store.writings import comments_between, stored_on
from yakiu.writer.ask import Pen

GAMES = 5
# 画面の側のテスト（src/data/site.test.ts）も読む、架空のデータ。形を変えたら書き直す
SAMPLE = Path(__file__).parents[3] / "src/data/sample/written.json"
# 架空の試合の、決勝点の打席のページ
DECIDING = "/npb/game/101/score?index=0120300"
# リーグを引くために、記号だけは本物と同じものを使う
CODES = {"kmm": "db", "ymn": "c"}


LINKS = (
    Link("架空の見本スポーツ", "https://sports.example.com/1", "sports.example.com"),
    Link("架空の見本新聞", "https://news.example.org/2", "news.example.org"),
)


def _real(text: str) -> str:
    for sample, code in CODES.items():
        text = text.replace(sample, code)
    # 書き出したデータを公開リポジトリに置くので、見本の印を入れる
    return text.replace("見　本", "架空の見本")


class Copies:
    """集めてある写し。最後の試合の分はまだない。"""

    def __init__(self, missing: int = GAMES, *, same_day: bool = False) -> None:
        days = [DAY + timedelta(days=min(x, 1) if same_day else x) for x in range(GAMES)]
        rows = [row(day, n, (1, 0)) for n, day in enumerate(days, 1)]
        self.files = {"/games/2031/schedule_05_detail.html": _real(schedule_html(*rows))} | {
            f"/scores/2031/{day:%m%d}/db-c-{n:02}/box.html": _real(home_win(day, n))
            for n, day in enumerate(days, 1)
            if n != missing
        }

        self.asked: list[str] = []

    def read(self, name: str) -> str | None:
        self.asked.append(name.removeprefix(NPB_HOST))
        return self.files.get(self.asked[-1])

    def write(self, name: str, text: str) -> None:
        raise AssertionError((name, text))


class World:
    def __init__(self, *, enabled: bool = True) -> None:
        self.database = MemoryDatabase()
        set_enabled(self.database, Source.NPB, enabled=enabled)
        # 理由が分かった選手と、分からない選手
        gone = [
            RosterMove(DAY, team, MoveKind.REMOVED, name, name, "投手")
            for team, name in (("db", "架空の見本 太郎"), ("c", "架空の見本 次郎"))
        ]
        save_moves(self.database, gone)
        save_absence(self.database, Absence(gone[0].player_id, "右ひじの張り", LINKS), DAY, DAY)
        self.put: list[str] = []
        self.asked: list[str] = []
        # その日の朝のファイル。ふだんの再生にはない
        self.notes = Reply(404, b"")
        self.claude = ScriptedClaude()

    def _keep(self, name: str, text: str) -> None:
        {SITE_FILE: self.put, ROUTINE_FILE: self.asked}[name].append(text)

    def preview(
        self,
        *replies: object,
        copies: Copies | None = None,
        left: float = 1800,
        wanted: date | None = None,
        more: bool = False,
        clock: Iterator[float] | None = None,
    ) -> Shown:
        self.claude = ScriptedClaude(*replies)
        pen = Pen(self.claude.client, book_for(self.database, Place.STAGING, DAY))
        now = datetime(2032, 1, 10, tzinfo=UTC)
        return preview(
            Studio(self.database, pen, lambda: next(clock) if clock else left, lambda: now),
            copies or Copies(),
            self._keep,
            here=Place.STAGING,
            wanted=wanted,
            more=more,
            season=Season(2031, range(5, 6), GAMES, DAY),
            teams={name: CODES[code] for name, code in TEAMS.items()},
            opener=lambda _host, _path: self.notes,
        )


REVIEW = {
    "headline": {"text": "勝敗は当てたで", "facts": ["f1"]},
    "points": [{"label": "接戦の読みは当たり", "hit": True, "facts": ["f1"]}],
    "body": {"text": "ワイの読みどおりや。点は入らんかったけどな", "facts": ["f1"]},
    "fan_home": {"text": "勝ったからヨシ", "facts": ["f1"]},
    "fan_visitor": {"text": "打ってくれ", "facts": ["f1"]},
}
# 図の2つの形が、画面の書き方に直ることも見る
SECTIONS = [
    {"title": "打線", "body": "先発に合っとる", "facts": ["f10"], "figure": "f10"},
    {"title": "勢い", "body": "ここまで負けなしや", "facts": ["f17"], "figure": "f17"},
]
WITH_FIGURES = {**PREDICTION, "sections": SECTIONS}
CENTRAL = {"comment": {"text": "DeNA、4勝0敗は草", "facts": ["f1"]}}
PACIFIC = {"comment": {"text": "まだ0勝0敗、ここからや", "facts": ["f1"]}}
REPLIES = (WITH_FIGURES, CLEAN, REVIEW, CLEAN, CENTRAL, CLEAN, PACIFIC, CLEAN)


def _save_pitches(database: MemoryDatabase, day: date) -> None:
    """決勝点の打席だけを、スポーツナビから読んである形にする。"""
    set_enabled(database, Source.SPORTSNAVI, enabled=True)
    found = {
        week_path(day): {str(day): {"c-db": "101"}},
        DECIDING: [{"kind": "架空の見本", "speed": 138}],
    }
    for path, each in found.items():
        save_page(database, Source.SPORTSNAVI, path, day, Page(State.READ, json.dumps(each)))


def _with_story(world: World, day: date) -> Mapping[str, object]:
    """その日の朝のファイルに因縁を1つ置き、それを話した予想の返事を返す。"""
    links = [{"name": x.name, "url": x.url} for x in LINKS]
    story = {
        "gameId": f"{day.isoformat()}-db-c-04",
        "fact": "架空の見本は、古巣との対決",
        "links": links,
    }
    body = {"date": day.isoformat(), "absences": [], "stories": [story], "kpt": []}
    world.notes = Reply(200, json.dumps(body).encode())
    told = {"title": "古巣", "body": "燃えんわけないやろ", "facts": ["f21"], "figure": ""}
    return {**WITH_FIGURES, "sections": [*SECTIONS, told]}


def test_記録のそろった最後の日を書いて画面のデータにする() -> None:
    world = World()
    day = DAY + timedelta(days=GAMES - 2)
    _save_pitches(world.database, day)
    extra = {"extra": {"text": "架空の見本の138kmや", "facts": ["f1"]}}
    first = _with_story(world, day)
    done = world.preview(first, *REPLIES[1:4], extra, CLEAN, *REPLIES[4:])
    assert done.day == day
    assert [len(x.written) for x in (done.predictions, done.reviews, done.comments)] == [1, 1, 2]
    (text,) = world.put
    site = json.loads(text)["site"]
    assert site["notice"] == NOTICE
    (game,) = site["games"]
    assert game["prediction"]["publishedAt"] == "2031-05-06T11:00"
    assert game["result"]["updatedAt"] == "2031-05-06T22:00"
    assert game["startsAt"] == "14:00"
    assert json.loads(text) == json.loads(SAMPLE.read_text(encoding="utf-8"))


def test_選んだ日の試合を全部出す() -> None:
    world = World()
    done = world.preview(copies=Copies(missing=0, same_day=True))
    assert done.day == DAY + timedelta(days=1)
    # 前の日の1試合のほかは、全部この日
    assert len(json.loads(world.put[0])["site"]["games"]) == GAMES - 1


@pytest.mark.parametrize(
    "first",
    [
        schedule_path(date(YEARS[0].year, YEARS[0].months[0], 1)),
        awards_path(AWARD_YEARS[0], "cl"),
    ],
)
def test_前の年や表彰のページの形が違っても予想は書く(first: str) -> None:
    copies = Copies()
    copies.files[first] = "<p>形の違うページ</p>"
    done = World().preview(*REPLIES, copies=copies)
    assert first in copies.asked
    assert len(done.predictions.written) == 1


def test_日を選んで書かせると前に書いた日と一緒に出す() -> None:
    world = World()
    earlier, last = (DAY + timedelta(days=x) for x in (GAMES - 3, GAMES - 2))
    world.preview(*REPLIES)
    assert world.preview(wanted=earlier).day == earlier
    site = json.loads(world.put[-1])["site"]
    games = {x["date"]: x for x in site["games"]}
    assert sorted(games) == [str(earlier), str(last)]
    assert games[str(earlier)]["result"]["updatedAt"] == "2031-05-05T22:00"
    # 先に書いた新しい日は、文も順位表も、そのまま残る
    first = json.loads(world.put[0])["site"]
    assert games[str(last)] == first["games"][0]
    assert (site["today"], site["standings"]) == (first["today"], first["standings"])
    # 反省は、まだ書いていない日の分も頼む（PRC-notes）
    asked = json.loads(world.asked[-1])
    assert (asked["date"], asked["games"]) == ("2031-05-07", site["games"][1:])


def test_新しい日を書き足すとページの今日と順位表が進む() -> None:
    world = World()
    for day, played in ((1, 2), (3, 4)):
        world.preview(wanted=DAY + timedelta(days=day))
        site = json.loads(world.put[-1])["site"]
        assert site["today"] == site["standings"]["through"] == str(DAY + timedelta(days=day))
        (row,) = (x for y in site["standings"]["leagues"] for x in y["rows"] if x["team"] == "db")
        assert row["wins"] == played
    # 間の日は書いていないので出さない
    assert len(site["games"]) == 2


def test_前の日の記録がない開幕の日は一言も書かせずに止まる() -> None:
    world = World()
    with pytest.raises(RuntimeError, match="1試合も"):
        world.preview(CENTRAL, CLEAN, PACIFIC, CLEAN, wanted=DAY)
    assert not world.put
    assert not world.claude.calls


def test_記録のない日を選んだら始めない() -> None:
    world = World()
    with pytest.raises(RuntimeError, match="使える試合"):
        world.preview(wanted=DAY + timedelta(days=GAMES))
    assert not world.put


def test_次の朝に反省を書いてもらう試合を頼む() -> None:
    world = World()
    world.preview(*REPLIES)
    (asked,) = [json.loads(x) for x in world.asked]
    assert asked["date"] == "2031-05-07"
    assert asked["games"] == json.loads(world.put[0])["site"]["games"]
    # 理由がもう分かった選手は頼まない
    assert [x["name"] for x in asked["players"]] == ["架空の見本 次郎"]


def test_もう一度動かすと同じ日を書き直す() -> None:
    world = World()
    world.preview(*REPLIES)
    assert len(world.preview(*REPLIES).predictions.written) == 1
    assert len(world.put) == 2


def test_書き直しで文を書けなければ前の文に戻す() -> None:
    world = World()
    world.preview(*REPLIES)
    # 予想と一言2つが、どれも書けない。答え合わせは前のものが戻るので、頼まない
    done = world.preview(*[TimeoutError("x")] * 3)
    assert len(done.restored) == 3
    assert world.put[1] == world.put[0]
    # 予想は書けても、答え合わせを書けなければ、予想も前のものに戻す
    other = {**WITH_FIGURES, "teaser": {"text": "先発が粘るやろ。", "facts": ["f2"]}}
    done = world.preview(other, CLEAN, *[TimeoutError("x")] * 3)
    assert (len(done.predictions.written), len(done.restored)) == (1, 3)
    assert world.put[2] == world.put[0]


def test_書けないまま途中で止まっても続きで前の文に戻す(monkeypatch: pytest.MonkeyPatch) -> None:
    world = World()
    world.preview(*REPLIES)
    with monkeypatch.context() as patch:
        # 文のない予想を残した直後に打ち切られた形
        patch.setattr("yakiu.jobs.preview.put_back", _cut)
        with pytest.raises(KeyboardInterrupt):
            world.preview(TimeoutError("x"))
    done = world.preview(*REPLIES[4:], wanted=DAY + timedelta(days=GAMES - 2), more=True)
    assert len(done.restored) == 1
    assert world.put[1] == world.put[0]


def _cut(*_: object) -> None:
    raise KeyboardInterrupt


def test_続きの回で答え合わせを書けなくても前の文に戻す() -> None:
    world = World()
    world.preview(*REPLIES)
    clock = chain([1800, 1800, 1700], repeat(1500))
    other = {**WITH_FIGURES, "teaser": {"text": "先発が粘るやろ。", "facts": ["f2"]}}
    world.preview(other, CLEAN, clock=clock)
    day = DAY + timedelta(days=GAMES - 2)
    done = world.preview(TimeoutError("x"), *REPLIES[4:], wanted=day, more=True)
    assert len(done.restored) == 1
    assert world.put[2] == world.put[0]


def test_1回の長さを超えたら残りを次の回に回し続きだけを書く() -> None:
    world = World()
    # 予想を書き始めたあとに、この回の分を使い切る
    clock = chain([1800, 1800, 1700], repeat(1500))
    first = world.preview(WITH_FIGURES, CLEAN, clock=clock)
    day = str(DAY + timedelta(days=GAMES - 2))
    assert len(first.predictions.written) == 1
    assert [len(x.left) for x in (first.reviews, first.comments)] == [1, 2]
    second = world.preview(REVIEW, CLEAN, CENTRAL, CLEAN, PACIFIC, CLEAN, more=True)
    assert [x.left for x in (second.predictions, second.reviews, second.comments)] == [[], [], []]
    assert [len(x.written) for x in (second.reviews, second.comments)] == [1, 2]
    (game,) = json.loads(world.put[-1])["site"]["games"]
    assert (game["date"], game["prediction"]["score"]) == (day, {"home": 4, "visitor": 3})
    # もう書いた分は、続きを頼んでも呼ばない
    world.preview(more=True)
    assert not world.claude.calls


def test_答え合わせを始めたあとに回の長さを超えても文を残す() -> None:
    world = World()
    # 答え合わせを始めると決めた直後に、この回の分を使い切る
    clock = chain([1800] * 5, repeat(1500))
    done = world.preview(WITH_FIGURES, CLEAN, REVIEW, CLEAN, clock=clock)
    assert [len(x.written) for x in (done.predictions, done.reviews)] == [1, 1]
    assert len(done.comments.left) == 2


def test_続きでは済んでいないリーグの一言だけを書く() -> None:
    world = World()
    day = DAY + timedelta(days=GAMES - 2)
    world.preview(WITH_FIGURES, CLEAN, REVIEW, CLEAN, CENTRAL, CLEAN, TimeoutError("x"))
    done = world.preview(PACIFIC, CLEAN, more=True)
    assert done.comments.written == ["pacific"]
    told = comments_between(world.database, "central", day, day + timedelta(days=1))
    assert told == ("DeNA、4勝0敗は草",)


def test_文を書けなくても計算と材料を渡す() -> None:
    world = World()
    done = world.preview(*[TimeoutError("x")] * 3)
    assert len(done.predictions.bare) == 1
    (game,) = json.loads(world.put[0])["site"]["games"]
    assert game["prediction"]["score"] is None
    assert game["prediction"]["materials"]
    assert game["prediction"]["writing"] is None
    # 採点がなくても、結果は出す（SCR-game）
    assert game["result"]["score"] == {"home": 1, "visitor": 0}
    assert game["result"]["updatedAt"] == "2031-05-06T22:00"
    assert game["result"]["writing"] is None


def test_時間が足りなければ前の分を消さずに止まる() -> None:
    world = World()
    world.preview(*REPLIES)
    with pytest.raises(TimeoutError):
        world.preview(left=1)
    assert len(world.put) == 1
    assert len(stored_on(world.database, DAY + timedelta(days=GAMES - 2))) == 1


def test_写しが1枚もなければ画面のデータを置かない() -> None:
    world = World()
    with pytest.raises(RuntimeError, match="そろった日"):
        world.preview(copies=Copies(missing=1))
    assert not world.put


def test_取り込みのスイッチが切れていれば始めない() -> None:
    world = World(enabled=False)
    with pytest.raises(StoppedError):
        world.preview()


def test_得点の土台と増減を足すと見込みになる() -> None:
    world = World()
    world.preview(*REPLIES)
    (game,) = json.loads(world.put[0])["site"]["games"]
    told = game["prediction"]
    for side in ("home", "visitor"):
        total = sum(x["runs"][side] for x in told["materials"])
        assert total == pytest.approx(told["expected"][side])
    assert date.fromisoformat(game["date"]) == DAY + timedelta(days=GAMES - 2)
