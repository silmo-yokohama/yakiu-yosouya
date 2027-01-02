# 仕様: PRC-backfill, PRC-budget, PRC-stop, PRC-trouble
# 設計: ARC-services, ARC-guards
from collections.abc import Callable
from datetime import date

import httpx2
import pytest
from anthropic import Anthropic

from tests.samples import MemoryDatabase, claude_reply
from yakiu.domain.duels import Ledger, PitcherYear
from yakiu.domain.usage import Place, Usage
from yakiu.jobs import work
from yakiu.jobs.awards import AWARD_YEARS
from yakiu.jobs.backfill import PAGES_A_DAY, Library, Progress, SeasonError, Shelf
from yakiu.jobs.gate import Gate, OverBudgetError
from yakiu.jobs.ingest import Outcome
from yakiu.jobs.work import Desk, UnknownJobError, run
from yakiu.sources.fetch import FetchError
from yakiu.sources.page import PageError
from yakiu.store.database import Database
from yakiu.store.duels import save_season
from yakiu.store.switches import Source, set_enabled


class Office:
    """架空の外とのやりとり。頼んだことを覚えておく。"""

    def __init__(
        self,
        here: Place = Place.PRODUCTION,
        page: str | None = "架空の見本",
        today: date = date(2031, 5, 3),
        copies: Shelf | None = None,
    ) -> None:
        self.alerts: list[str] = []
        self.pages: list[str] = []
        self.limits: list[int] = []
        self.page = page
        self.claude_calls = 0
        database = MemoryDatabase()
        used = {Place.PRODUCTION: Usage(1234.56, 2_000_000), Place.STAGING: Usage(4e-7, 1)}
        self.desk = Desk(
            gate=Gate(here, lambda: used, lambda: database, self.connect_claude),
            open_pages=self.open_pages,
            copies=copies,
            alert=lambda subject, text: self.alerts.append(f"{subject} {text}"),
            today=today,
        )

    def open_pages(self, limit: int) -> Callable[[str], str]:
        self.limits.append(limit)
        return self.fetch

    def connect_claude(self) -> Anthropic:
        self.claude_calls += 1
        answer = claude_reply({"type": "text", "text": "架空の見本"})
        http = httpx2.Client(transport=httpx2.MockTransport(lambda _: answer))
        return Anthropic(api_key="sample", http_client=http)

    def fetch(self, path: str) -> str:
        self.pages.append(path)
        if self.page is None:
            message = "断られた"
            raise FetchError(message)
        return self.page


def test_使った量を数字だけで返す() -> None:
    assert run(Office().desk, {"job": "usage"}) == {
        "prod": {"DPU": 1234.56, "MB": 2.0},
        "stg": {"DPU": 4e-7, "MB": 1e-6},
    }


def test_線を下げて頼むとデータベースを使う仕事が止まり知らせが出る() -> None:
    office = Office()
    with pytest.raises(OverBudgetError):
        run(office.desk, {"job": "switch", "source": "npb", "enabled": True, "share": 0})
    assert len(office.alerts) == 1
    assert "使った量で止めた（prod）" in office.alerts[0]


def test_スイッチを入れて切れる() -> None:
    office = Office()
    on = {"job": "switch", "source": "npb", "enabled": True}
    assert run(office.desk, on) == {"npb": True}
    assert run(office.desk, {**on, "enabled": False}) == {"npb": False}


def test_スイッチの向きがはっきりしなければ変えない() -> None:
    office = Office()
    with pytest.raises(TypeError):
        run(office.desk, {"job": "switch", "source": "npb", "enabled": "false"})
    assert len(office.alerts) == 1


def test_ページは1枚だけ読み中身を返さない() -> None:
    office = Office()
    assert run(office.desk, {"job": "probe"}) == {"文字の数": 5}
    assert (office.limits, len(office.pages)) == ([1], 1)


@pytest.mark.parametrize(
    ("today", "month"),
    [
        (date(2031, 1, 31), "03"),
        (date(2031, 2, 28), "03"),
        (date(2031, 3, 1), "03"),
        (date(2031, 7, 1), "07"),
        (date(2031, 11, 30), "11"),
        (date(2031, 12, 31), "11"),
    ],
)
def test_試合のない月はその年の試合のある月のページを読む(today: date, month: str) -> None:
    office = Office(today=today)
    run(office.desk, {"job": "probe"})
    assert office.pages == [f"/games/2031/schedule_{month}_detail.html"]


@pytest.mark.parametrize("job", ["probe", "backfill"])
def test_検証環境からは取得元を読みに行かない(job: str) -> None:
    office = Office(Place.STAGING)
    with pytest.raises(PermissionError):
        run(office.desk, {"job": job})
    assert office.pages == []


@pytest.mark.parametrize("here", list(Place))
def test_どちらの環境からもAIを呼べて使った量だけを返す(here: Place) -> None:
    assert run(Office(here).desk, {"job": "claude"}) == {"入れた量": 20, "出た量": 5}


def test_使った量の線を超えていればAIを呼ばずに止まる() -> None:
    office = Office()
    with pytest.raises(OverBudgetError):
        run(office.desk, {"job": "claude", "share": 0})
    assert office.claude_calls == 0


def test_断られたら知らせて止まる() -> None:
    office = Office(page=None)
    with pytest.raises(FetchError):
        run(office.desk, {"job": "probe"})
    assert "更新に失敗した（prod）" in office.alerts[0]
    assert len(office.pages) == 1


def test_知らない仕事は知らせて止まる() -> None:
    office = Office()
    with pytest.raises(UnknownJobError):
        run(office.desk, {"job": "morning"})
    assert len(office.alerts) == 1


def test_写しの置き場がなければ記録を集め始めない() -> None:
    office = Office()
    with pytest.raises(RuntimeError, match="写しの置き場"):
        run(office.desk, {"job": "backfill"})
    assert office.pages == []


class EmptyShelf:
    """何も置いていない置き場。"""

    def read(self, _: str) -> str | None:
        return None

    def write(self, _name: str, _text: str) -> None:
        return


def test_記録集めは数と読めない言葉だけを返し理由はメールで知らせる(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def collect(_database: Database, _library: Library, outcome: Outcome) -> Progress:
        outcome.saved.append("見本1")
        outcome.waiting["見本2"] = "続きあり"
        outcome.rejected["見本3"] = ("得点が合わない（3 と 2）",)
        outcome.unknown_words.add("右中？")
        return Progress(left=9, left_in_first_part=4, differing=["見本4"])

    monkeypatch.setattr(work, "collect", collect)
    monkeypatch.setattr(work, "collect_duels", lambda _database, _page: 2)
    monkeypatch.setattr(work, "collect_awards", lambda _database, _page: 1)
    office = Office(copies=EmptyShelf())
    years = tuple(PitcherYear(2030, "kmm", x, sure=x == "見本 太郎") for x in ("見本 太郎", "見本"))
    save_season(office.desk.gate.open(), Ledger((), years))
    assert run(office.desk, {"job": "backfill"}) == {
        "取ったページ": 0,
        "残した試合": 1,
        "残せない試合": 2,
        "読めない言葉": ["右中？"],
        "7月5日までの残り": 4,
        "全部の残り": 9,
        "公式の結果と合わない試合": 1,
        "相手別の勝敗の残りの年": 2,
        "表彰の残りの年": 1,
        "勝ち負けの合わない投手": 1,
    }
    assert office.alerts == [
        "残せない試合があった（prod） 見本2: 続きあり\n見本3: 得点が合わない（3 と 2）",
        "公式の結果と合わない試合（prod） 見本4",
    ]


def test_記録集めが途中で止まってもそれまでに残せなかった試合を知らせる(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def collect(_database: Database, _library: Library, outcome: Outcome) -> Progress:
        outcome.rejected["見本1"] = ("打点が合わない",)
        message = "断られた"
        raise FetchError(message)

    monkeypatch.setattr(work, "collect", collect)
    monkeypatch.setattr(work, "collect_duels", lambda _database, _page: 2)
    monkeypatch.setattr(work, "collect_awards", lambda _database, _page: 1)
    office = Office(copies=EmptyShelf())
    with pytest.raises(FetchError):
        run(office.desk, {"job": "backfill"})
    first, second = office.alerts
    assert first == "残せない試合があった（prod） 見本1: 打点が合わない"
    assert "更新に失敗した（prod）" in second


@pytest.mark.parametrize("error", [PageError("見出しが違う"), SeasonError("858に足りない")])
def test_話に使う分を読めなくても試合の記録は集める(
    error: Exception, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(_database: Database, _page: object) -> int:
        raise error

    monkeypatch.setattr(work, "collect_duels", broken)
    monkeypatch.setattr(work, "collect_awards", broken)
    monkeypatch.setattr(work, "collect", lambda *_: Progress(3, 1, []))
    office = Office(copies=EmptyShelf())
    answer = run(office.desk, {"job": "backfill"})
    assert isinstance(answer, dict)
    assert (answer["全部の残り"], answer["相手別の勝敗の残りの年"]) == (3, None)
    assert answer["表彰の残りの年"] is None
    assert office.alerts == [
        f"相手別の勝敗を読めない（prod） {error}",
        f"表彰を読めない（prod） {error}",
    ]


def test_前の年の分で枚数を使い切った日も失敗にしない(monkeypatch: pytest.MonkeyPatch) -> None:
    def duels(_database: Database, page: Callable[[str], str]) -> int:
        for number in range(PAGES_A_DAY):
            page(f"/{number}")
        return 2

    monkeypatch.setattr(work, "collect_duels", duels)
    office = Office(copies=EmptyShelf())
    set_enabled(office.desk.gate.open(), Source.NPB, enabled=True)
    answer = run(office.desk, {"job": "backfill"})
    assert isinstance(answer, dict)
    assert (answer["取ったページ"], len(office.pages)) == (PAGES_A_DAY, PAGES_A_DAY)
    assert (answer["全部の残り"], answer["7月5日までの残り"]) == (858, None)
    assert answer["表彰の残りの年"] == len(AWARD_YEARS)
    assert office.alerts == []


def test_話に使う分を試合より先に集める(monkeypatch: pytest.MonkeyPatch) -> None:
    order: list[str] = []

    def duels(_database: Database, _page: object) -> int:
        order.append("相手別")
        return 0

    def awards(_database: Database, _page: object) -> int:
        order.append("表彰")
        return 0

    def games(*_: object) -> Progress:
        order.append("試合")
        return Progress(3, 1, [])

    monkeypatch.setattr(work, "collect_duels", duels)
    monkeypatch.setattr(work, "collect_awards", awards)
    monkeypatch.setattr(work, "collect", games)
    run(Office(copies=EmptyShelf()).desk, {"job": "backfill"})
    assert order == ["相手別", "表彰", "試合"]
