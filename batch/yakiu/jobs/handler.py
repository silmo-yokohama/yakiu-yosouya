# 設計: ARC-services, ARC-guards
"""Lambda の入口。AWS の道具をそろえて、仕事に渡す。"""

import os
import time
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Protocol
from zoneinfo import ZoneInfo

import boto3
from anthropic import Anthropic

from yakiu.domain.usage import Place, Usage
from yakiu.jobs.gate import Gate
from yakiu.jobs.pitches import PAGES_A_DAY
from yakiu.jobs.work import Answer, Desk, Event, run
from yakiu.sources.fetch import NPB_HOST, Pages
from yakiu.sources.sportsnavi import SPORTSNAVI_HOST
from yakiu.store.clusters import read_clusters
from yakiu.store.connect import connect
from yakiu.store.copies import Copies, find_bucket
from yakiu.store.usage import read_usage
from yakiu.writer import claude

NOTHING = Usage(0, 0)


class Context(Protocol):
    """Lambda が渡すもののうち、ここで使う分。"""

    def get_remaining_time_in_millis(self) -> int: ...


def handler(event: Event, context: Context) -> Answer:
    region = os.environ["AWS_REGION"]
    topic = os.environ["ALERT_TOPIC"]
    here = Place(os.environ["PLACE"])
    now = datetime.now(UTC)
    # 写しの置き場は本番にだけある。検証環境は、本番が書いた名前を読む（infra/storage.tf）
    bucket = os.environ.get("COPIES_BUCKET") or find_bucket(
        boto3.client("ssm"), os.environ.get("COPIES_NAME")
    )
    data = os.environ.get("DATA_BUCKET")
    clusters = read_clusters(boto3.client("ssm"), os.environ["CLUSTER_IDS"])
    # 自分の側が見つからないのに0と数えると、止める線が消える
    mine = clusters[here]

    def used() -> Mapping[Place, Usage]:
        cloudwatch = boto3.client("cloudwatch")
        return {
            place: read_usage(cloudwatch, clusters[place], now) if place in clusters else NOTHING
            for place in Place
        }

    def connect_claude() -> Anthropic:
        # 番号は、手で置く（docs/operations/runbook.md）
        ids = claude.read_ids(boto3.client("ssm"), os.environ["CLAUDE_IDS"])
        return claude.connect(boto3.client("sts"), ids)

    def alert(subject: str, text: str) -> None:
        # SNS の件名は英数字だけなので、日本語は本文に入れる
        boto3.client("sns").publish(
            TopicArn=topic, Subject=f"yakiu-{here}", Message=f"{subject}\n\n{text}"
        )

    return run(
        Desk(
            gate=Gate(
                here=here,
                used=used,
                connect=lambda: connect(boto3.client("dsql"), mine, region),
                connect_claude=connect_claude,
            ),
            open_pages=lambda limit: Pages(NPB_HOST, limit, time.sleep),
            fetch_sportsnavi=Pages(SPORTSNAVI_HOST, PAGES_A_DAY, time.sleep),
            copies=Copies(boto3.client("s3"), bucket) if bucket else None,
            put_data=Copies(boto3.client("s3"), data).write if data else None,
            remaining=lambda: context.get_remaining_time_in_millis() / 1000,
            alert=alert,
            note=print,
            today=now.astimezone(ZoneInfo("Asia/Tokyo")).date(),
            now=lambda: datetime.now(UTC),
        ),
        event,
    )
