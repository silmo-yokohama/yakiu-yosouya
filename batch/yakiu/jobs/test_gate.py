# 仕様: PRC-budget
# 設計: ARC-guards
from dataclasses import replace

import pytest
from anthropic import Anthropic

from tests.samples import MemoryDatabase
from yakiu.domain.usage import Place, Usage
from yakiu.jobs.gate import Gate, OverBudgetError
from yakiu.store.database import Database


def gate(dpu: float, opened: list[str], *, share: float = 1) -> Gate:
    def connect() -> Database:
        opened.append("つないだ")
        return MemoryDatabase()

    def connect_claude() -> Anthropic:
        opened.append("Claude につないだ")
        return Anthropic(api_key="sample")

    used = {Place.PRODUCTION: Usage(dpu, 0), Place.STAGING: Usage(0, 0)}
    return Gate(Place.PRODUCTION, lambda: used, connect, connect_claude, share)


def test_量が線の下ならつなぐ() -> None:
    opened: list[str] = []
    gate(70_000, opened).open()
    gate(70_000, opened).open_claude()
    assert opened == ["つないだ", "Claude につないだ"]


def test_量が線を超えたらつながずに止まる() -> None:
    opened: list[str] = []
    with pytest.raises(OverBudgetError, match="71%"):
        gate(71_000, opened).open()
    with pytest.raises(OverBudgetError, match="71%"):
        gate(71_000, opened).open_claude()
    assert opened == []


def test_量を読めなければつながない() -> None:
    def unreadable() -> dict[Place, Usage]:
        raise TimeoutError

    opened: list[str] = []
    with pytest.raises(TimeoutError):
        replace(gate(0, opened), used=unreadable).open()
    assert opened == []
