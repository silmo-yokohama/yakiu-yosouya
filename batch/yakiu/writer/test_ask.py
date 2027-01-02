# 仕様: PRC-budget, PRC-morning
# 設計: ARC-services, ARC-guards
"""架空の Claude API で確かめる。"""

from dataclasses import dataclass, field

import httpx2
import pytest

from tests.samples import ScriptedClaude, claude_reply
from yakiu.domain.spend import LIGHT_MODEL, MAIN_MODEL, Level, Tokens, cost_of
from yakiu.writer.ask import (
    MAX_TOKENS,
    Call,
    Pen,
    Question,
    StoppedWritingError,
    UnusableReplyError,
    ask,
)


@dataclass(frozen=True, slots=True)
class Shape:
    text: str
    facts: tuple[str, ...]


QUESTION = Question("試し", "役割", "頼みごと", Shape, "low")
GOOD = {"text": "勝つわ", "facts": ["f1"]}


@dataclass
class Book:
    """テスト用の帳簿。"""

    now: Level = Level.NORMAL
    calls: list[Call] = field(default_factory=list)

    def level(self) -> Level:
        return self.now

    def record(self, call: Call) -> None:
        self.calls.append(call)


def test_決めた形で受け取り使った額を残す() -> None:
    claude, book = ScriptedClaude(GOOD), Book()
    assert ask(Pen(claude.client, book), QUESTION) == Shape("勝つわ", ("f1",))
    tokens = Tokens(20, 0, 0, 5)
    assert book.calls == [
        Call("msg_sample", "試し", MAIN_MODEL, tokens, cost_of(MAIN_MODEL, tokens))
    ]


def test_形は余分な項目を許さずに送る() -> None:
    claude = ScriptedClaude(GOOD)
    ask(Pen(claude.client, Book()), QUESTION)
    (sent,) = claude.calls
    config = sent["output_config"]
    assert isinstance(config, dict)
    assert config["effort"] == "low"
    assert config["format"]["schema"]["additionalProperties"] is False
    assert sent["model"] == MAIN_MODEL


def test_80ドルを超えた日は軽いモデルで書く() -> None:
    claude, book = ScriptedClaude(GOOD), Book(Level.LIGHT)
    ask(Pen(claude.client, book), QUESTION)
    assert claude.calls[0]["model"] == LIGHT_MODEL
    assert book.calls[0].model == LIGHT_MODEL


def test_止める線に届いていたら呼ばない() -> None:
    claude = ScriptedClaude()
    with pytest.raises(StoppedWritingError):
        ask(Pen(claude.client, Book(Level.STOPPED)), QUESTION)
    assert not claude.calls


@pytest.mark.parametrize("stop", ["refusal", "schema_enforcement_failed", "max_tokens"])
def test_最後まで書けていない返事は使わず額は残す(stop: str) -> None:
    text = '{"text": "勝つわ", "facts": []}'
    book = Book()
    reply = claude_reply({"type": "text", "text": text}, stop=stop)
    with pytest.raises(UnusableReplyError, match=stop):
        ask(Pen(ScriptedClaude(reply).client, book), QUESTION)
    assert len(book.calls) == 1


@pytest.mark.parametrize(
    "reply",
    [
        claude_reply({"type": "text", "text": '{"text": "途中'}, stop="max_tokens"),
        httpx2.ReadTimeout("遅い"),
    ],
)
def test_使った量が分からない失敗はいちばん多い額で数える(reply: object) -> None:
    book = Book()
    with pytest.raises(UnusableReplyError):
        ask(Pen(ScriptedClaude(reply).client, book), QUESTION)
    (call,) = book.calls
    assert call.cost >= cost_of(MAIN_MODEL, Tokens(0, 0, 0, MAX_TOKENS))


def test_断られた呼び出しは額を残さずやり直さない() -> None:
    busy = httpx2.Response(529, json={"error": {"type": "overloaded_error", "message": "x"}})
    claude, book = ScriptedClaude(busy), Book()
    with pytest.raises(UnusableReplyError):
        ask(Pen(claude.client, book), QUESTION)
    assert not book.calls
    assert len(claude.calls) == 1
