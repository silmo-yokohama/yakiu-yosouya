# 仕様: PRC-budget, PRC-stop, PRC-trouble
# 設計: ARC-services, ARC-guards
from datetime import date

import pytest

from tests.samples import MemoryDatabase
from yakiu.domain.usage import Place, Usage
from yakiu.jobs.gate import Gate, OverBudgetError
from yakiu.jobs.work import Desk, UnknownJobError, run
from yakiu.sources.fetch import FetchError


class Office:
    """架空の外とのやりとり。頼んだことを覚えておく。"""

    def __init__(
        self,
        here: Place = Place.PRODUCTION,
        page: str | None = "架空の見本",
        today: date = date(2031, 5, 3),
    ) -> None:
        self.alerts: list[str] = []
        self.pages: list[str] = []
        self.page = page
        self.claude_calls = 0
        database = MemoryDatabase()
        used = {Place.PRODUCTION: Usage(1234.56, 2_000_000), Place.STAGING: Usage(4e-7, 1)}
        self.desk = Desk(
            gate=Gate(here, lambda: used, lambda: database),
            fetch=self.fetch,
            ask_claude=self.ask_claude,
            alert=lambda subject, text: self.alerts.append(f"{subject} {text}"),
            today=today,
        )

    def ask_claude(self) -> tuple[int, int]:
        self.claude_calls += 1
        return 20, 5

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
    assert len(office.pages) == 1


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


def test_検証環境からは取得元を読みに行かない() -> None:
    office = Office(Place.STAGING)
    with pytest.raises(PermissionError):
        run(office.desk, {"job": "probe"})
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
