# 仕様: PRC-budget, PRC-morning
# 設計: ARC-services, ARC-guards
"""架空の Claude API で確かめる。"""

from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import httpx2
import pytest
from anthropic import Anthropic
from botocore.exceptions import ClientError

from tests.samples import ScriptedClaude, claude_reply
from yakiu.domain.spend import LIGHT_MODEL, MAIN_MODEL, Call, Level, Tokens, cost_of
from yakiu.writer.ask import (
    MAX_TOKENS,
    Pen,
    Question,
    StoppedWritingError,
    UnusableReplyError,
    ask,
)
from yakiu.writer.claude import connect
from yakiu.writer.test_claude import IDS, FakeSts

if TYPE_CHECKING:
    from types_boto3_sts import STSClient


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
    entries: dict[str, Call] = field(default_factory=dict)

    def level(self) -> Level:
        return self.now

    def record(self, call: Call) -> None:
        self.entries[call.entry_id] = call

    @property
    def calls(self) -> list[Call]:
        return list(self.entries.values())


def test_決めた形で受け取り使った額を残す() -> None:
    claude, book = ScriptedClaude(GOOD), Book()
    assert ask(Pen(claude.client, book), QUESTION) == Shape("勝つわ", ("f1",))
    tokens = Tokens(20, 0, 0, 5)
    (call,) = book.calls
    assert call == Call(call.entry_id, "試し", MAIN_MODEL, tokens, cost_of(MAIN_MODEL, tokens))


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
        ask(pen := Pen(claude.client, Book(Level.STOPPED)), QUESTION)
    assert not claude.calls
    assert pen.misses.total() == 1


@pytest.mark.parametrize("stop", ["refusal", "schema_enforcement_failed", "max_tokens"])
def test_最後まで書けていない返事は使わず額は残す(stop: str) -> None:
    text = '{"text": "勝つわ", "facts": []}'
    book = Book()
    reply = claude_reply({"type": "text", "text": text}, stop=stop)
    with pytest.raises(UnusableReplyError, match=stop):
        ask(pen := Pen(ScriptedClaude(reply).client, book), QUESTION)
    assert len(book.calls) == 1
    assert pen.misses == {f"{QUESTION.purpose}: 返事を使えない（{stop}）": 1}


@pytest.mark.parametrize(
    "reply",
    [
        claude_reply({"type": "text", "text": '{"text": "途中'}, stop="max_tokens"),
        httpx2.ReadTimeout("遅い"),
        httpx2.Response(200, json={}),
        httpx2.Response(200, text="<html></html>", headers={"content-type": "text/html"}),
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
    assert [x.cost for x in book.calls] == [0]
    assert len(claude.calls) == 1


def test_AWSから身分証をもらえなければ額を残さない() -> None:
    def refuse(**_: object) -> None:
        raise ClientError({"Error": {"Code": "AccessDenied"}}, "GetWebIdentityToken")

    sts = cast("STSClient", SimpleNamespace(get_web_identity_token=refuse))
    _check_unconnected(connect(sts, IDS, _http(httpx2.Response(200, json={}))))


def test_合札をもらえなければ額を残さない() -> None:
    sts = cast("STSClient", FakeSts())
    _check_unconnected(connect(sts, IDS, _http(httpx2.Response(401, json={}))))


def _http(reply: httpx2.Response) -> httpx2.Client:
    return httpx2.Client(transport=httpx2.MockTransport(lambda _: reply))


def _check_unconnected(client: Anthropic) -> None:
    book = Book()
    with pytest.raises(UnusableReplyError):
        ask(Pen(client, book), QUESTION)
    assert [x.cost for x in book.calls] == [0]


def test_呼んでいる間に打ち切られても額が残る() -> None:
    book = Book()

    def cut(_: httpx2.Request) -> httpx2.Response:
        raise KeyboardInterrupt

    client = Anthropic(
        api_key="sample", http_client=httpx2.Client(transport=httpx2.MockTransport(cut))
    )
    with pytest.raises(KeyboardInterrupt):
        ask(Pen(client, book), QUESTION)
    (call,) = book.calls
    assert call.cost >= cost_of(MAIN_MODEL, Tokens(0, 0, 0, MAX_TOKENS))


def test_値段の分からないモデルは呼ぶ前に止める() -> None:
    claude = ScriptedClaude()
    with pytest.raises(KeyError):
        ask(Pen(claude.client, Book(), main="知らないモデル"), QUESTION)
    assert not claude.calls
