# 仕様: PRC-budget
# 設計: ARC-services
"""架空の AWS と Claude API で確かめる。番号も身分証も作り物。"""

import json
from typing import TYPE_CHECKING, cast

import httpx2
import pytest
from anthropic import Anthropic, RateLimitError

from yakiu.writer.claude import ClaudeIds, NoReplyError, check, connect, read_ids

if TYPE_CHECKING:
    from types_boto3_ssm import SSMClient
    from types_boto3_sts import STSClient

IDS = ClaudeIds(organization="org", rule="rule", account="account", workspace="workspace")


class FakeSts:
    def __init__(self) -> None:
        self.asked: list[dict[str, object]] = []

    def get_web_identity_token(self, **asked: object) -> dict[str, str]:
        self.asked.append(asked)
        return {"WebIdentityToken": f"identity-{len(self.asked)}"}


class FakeSsm:
    def __init__(self, value: str) -> None:
        self.value = value
        self.names: list[str] = []

    def get_parameter(self, *, Name: str) -> dict[str, dict[str, str]]:  # noqa: N803
        self.names.append(Name)
        return {"Parameter": {"Value": self.value}}


def reply(*content: dict[str, object], stop: str = "end_turn") -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "id": "msg_sample",
            "type": "message",
            "role": "assistant",
            "model": "claude-opus-5-6",
            "content": list(content),
            "stop_reason": stop,
            "stop_sequence": None,
            "usage": {"input_tokens": 20, "output_tokens": 5},
        },
    )


class FakeClaude:
    """合札の交換には応じ、文を頼まれたら answer を返す。"""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, answer: httpx2.Response) -> None:
        self.exchanges: list[httpx2.Request] = []
        self.calls: list[httpx2.Request] = []
        self.sts = FakeSts()
        self.answer = answer
        monkeypatch.setattr(httpx2.HTTPTransport, "handle_request", lambda _, sent: self.take(sent))

    def take(self, sent: httpx2.Request) -> httpx2.Response:
        if sent.url.path == "/v1/oauth/token":
            self.exchanges.append(sent)
            token = {"access_token": "short", "token_type": "Bearer", "expires_in": 3600}
            return httpx2.Response(200, json=token)
        self.calls.append(sent)
        return self.answer

    def connect(self) -> Anthropic:
        return connect(cast("STSClient", self.sts), IDS)


def test_番号をパラメータから読む() -> None:
    values = {"organization": "org", "rule": "rule", "account": "account", "workspace": "workspace"}
    ssm = FakeSsm(json.dumps(values))
    assert read_ids(cast("SSMClient", ssm), "/sample/claude-ids") == IDS
    assert ssm.names == ["/sample/claude-ids"]


def test_番号が1つでも足りなければ止まる() -> None:
    with pytest.raises(KeyError):
        read_ids(cast("SSMClient", FakeSsm('{"organization": "org"}')), "/sample/claude-ids")


def test_役割の身分証を宛先を決めてもらい合札に替えて呼ぶ(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeClaude(monkeypatch, reply({"type": "text", "text": "つながった"}))
    check(fake.connect())

    assert [asked["Audience"] for asked in fake.sts.asked] == [["https://api.anthropic.com"]]
    (exchange,), (call,) = fake.exchanges, fake.calls
    sent = json.loads(exchange.content)
    assert sent["assertion"] == "identity-1"
    assert sent["organization_id"] == "org"
    assert sent["federation_rule_id"] == "rule"
    assert sent["service_account_id"] == "account"
    assert sent["workspace_id"] == "workspace"
    assert str(call.url) == "https://api.anthropic.com/v1/messages"
    assert call.headers["authorization"] == "Bearer short"


def test_文が返らなければ止まる(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(NoReplyError, match="refusal"):
        check(FakeClaude(monkeypatch, reply(stop="refusal")).connect())


def test_混んでいてもやり直さずに止まる(monkeypatch: pytest.MonkeyPatch) -> None:
    busy = {"error": {"type": "rate_limit_error", "message": "x"}}
    fake = FakeClaude(monkeypatch, httpx2.Response(429, json=busy))
    with pytest.raises(RateLimitError):
        check(fake.connect())
    assert len(fake.calls) == 1
