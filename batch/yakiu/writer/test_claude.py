# 仕様: PRC-budget
# 設計: ARC-services
"""架空の AWS と Claude API で確かめる。番号も身分証も作り物。"""

import json
from collections.abc import Callable
from typing import TYPE_CHECKING, cast

import httpx2
import pytest
from anthropic import Anthropic, DefaultHttpxClient, PermissionDeniedError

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


def client(answer: Callable[[httpx2.Request], httpx2.Response]) -> Anthropic:
    return Anthropic(
        auth_token="sample",  # noqa: S106
        max_retries=0,
        http_client=DefaultHttpxClient(transport=httpx2.MockTransport(answer)),
    )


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
    seen: list[httpx2.Request] = []

    def answer(_: httpx2.HTTPTransport, request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        if request.url.path == "/v1/oauth/token":
            token = {"access_token": "short", "token_type": "Bearer", "expires_in": 3600}
            return httpx2.Response(200, json=token)
        return reply({"type": "text", "text": "つながった"})

    monkeypatch.setattr(httpx2.HTTPTransport, "handle_request", answer)
    sts = FakeSts()
    check(connect(cast("STSClient", sts), IDS))

    assert [asked["Audience"] for asked in sts.asked] == [["https://api.anthropic.com"]]
    exchange, call = seen
    sent = json.loads(exchange.content)
    assert sent["assertion"] == "identity-1"
    assert sent["organization_id"] == "org"
    assert sent["federation_rule_id"] == "rule"
    assert sent["service_account_id"] == "account"
    assert sent["workspace_id"] == "workspace"
    assert str(call.url) == "https://api.anthropic.com/v1/messages"
    assert call.headers["authorization"] == "Bearer short"


def test_文が返らなければ止まる() -> None:
    with pytest.raises(NoReplyError, match="refusal"):
        check(client(lambda _: reply(stop="refusal")))


def test_断られたらやり直さずに止まる() -> None:
    calls: list[httpx2.Request] = []

    def refuse(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        return httpx2.Response(403, json={"error": {"type": "permission_error", "message": "x"}})

    with pytest.raises(PermissionDeniedError):
        check(client(refuse))
    assert len(calls) == 1
