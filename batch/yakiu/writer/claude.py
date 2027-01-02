# 仕様: PRC-budget
# 設計: ARC-services
"""Claude API へのつなぎ方。鍵は置かず、Lambda の役割の身分証を、すぐ切れる合札に替える。"""

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from anthropic import Anthropic, WorkloadIdentityCredentials
from botocore.exceptions import BotoCoreError, ClientError

from yakiu.domain.spend import MAIN_MODEL

if TYPE_CHECKING:
    import httpx2
    from anthropic.types import Message
    from types_boto3_ssm import SSMClient
    from types_boto3_sts import STSClient

API_URL = "https://api.anthropic.com"
# 身分証の宛先。infra/programs.tf の ClaudeApi の条件と同じ値にする。違うと AWS が身分証を出さない
AUDIENCE = "https://api.anthropic.com"
# 受け取ってすぐ合札に替えるので、短くする
TOKEN_SECONDS = 300
TIMEOUT_SECONDS = 60
# 考える分も入る。足りないと、返事が空のまま終わる
CHECK_MAX_TOKENS = 1024


@dataclass(frozen=True, slots=True)
class ClaudeIds:
    """つなぐ先の番号。鍵ではないが、公開の記録に出さない。"""

    organization: str
    rule: str
    account: str
    workspace: str


class NoIdentityError(RuntimeError):
    """身分証をもらえず、Claude API を呼んでいない。"""


class NoReplyError(RuntimeError):
    """つながったが、文が返らなかった。"""


def read_ids(ssm: "SSMClient", name: str) -> ClaudeIds:
    """name は、番号を JSON で置いた AWS のパラメータの名前。"""
    found = json.loads(ssm.get_parameter(Name=name)["Parameter"]["Value"])
    return ClaudeIds(
        organization=found["organization"],
        rule=found["rule"],
        account=found["account"],
        workspace=found["workspace"],
    )


def connect(sts: "STSClient", ids: ClaudeIds, http: "httpx2.Client | None" = None) -> Anthropic:
    """http は、テストで外へ出さないために差し替える。"""

    def identity() -> str:
        # 同じ身分証は1回しか使えないので、呼ばれるたびに新しくもらう
        try:
            return sts.get_web_identity_token(
                Audience=[AUDIENCE], SigningAlgorithm="RS256", DurationSeconds=TOKEN_SECONDS
            )["WebIdentityToken"]
        except (ClientError, BotoCoreError) as error:
            message = "AWS から身分証をもらえない"
            raise NoIdentityError(message) from error

    return Anthropic(
        credentials=WorkloadIdentityCredentials(
            identity_token_provider=identity,
            federation_rule_id=ids.rule,
            organization_id=ids.organization,
            service_account_id=ids.account,
            workspace_id=ids.workspace,
            http_client=http,
        ),
        base_url=API_URL,
        http_client=http,
        timeout=TIMEOUT_SECONDS,
        # 失敗しても自動でやり直さない（PRC-budget）
        max_retries=0,
    )


def check(client: Anthropic) -> "Message":
    """短い文を1回だけ書かせて、つながるかを見る。"""
    message = client.messages.create(
        model=MAIN_MODEL,
        max_tokens=CHECK_MAX_TOKENS,
        output_config={"effort": "low"},
        messages=[{"role": "user", "content": "「つながった」とだけ返してください。"}],
    )
    if not any(block.type == "text" and block.text.strip() for block in message.content):
        reason = f"文が返らなかった（{message.stop_reason}）"
        raise NoReplyError(reason)
    return message
