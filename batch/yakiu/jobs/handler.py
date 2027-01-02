# 設計: ARC-services, ARC-guards
"""Lambda の入口。AWS の道具をそろえて、仕事に渡す。"""

import os
import time
from collections.abc import Mapping
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import boto3

from yakiu.domain.usage import Place, Usage
from yakiu.jobs.gate import Gate
from yakiu.jobs.work import Answer, Desk, Event, run
from yakiu.sources.fetch import NpbPages
from yakiu.store.clusters import read_clusters
from yakiu.store.connect import connect
from yakiu.store.copies import Copies
from yakiu.store.usage import read_usage
from yakiu.writer import claude

NOTHING = Usage(0, 0)


def handler(event: Event, _context: object) -> Answer:
    region = os.environ["AWS_REGION"]
    topic = os.environ["ALERT_TOPIC"]
    here = Place(os.environ["PLACE"])
    now = datetime.now(UTC)
    # 写しの置き場は本番にだけある（infra/storage.tf）
    bucket = os.environ.get("COPIES_BUCKET")
    clusters = read_clusters(boto3.client("ssm"), os.environ["CLUSTER_IDS"])
    # 自分の側が見つからないのに0と数えると、止める線が消える
    mine = clusters[here]

    def used() -> Mapping[Place, Usage]:
        cloudwatch = boto3.client("cloudwatch")
        return {
            place: read_usage(cloudwatch, clusters[place], now) if place in clusters else NOTHING
            for place in Place
        }

    def ask_claude() -> tuple[int, int]:
        # 番号は、手で置く（docs/operations/runbook.md）
        ids = claude.read_ids(boto3.client("ssm"), f"/yakiu/{here}/claude-ids")
        usage = claude.check(claude.connect(boto3.client("sts"), ids)).usage
        return usage.input_tokens, usage.output_tokens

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
            ),
            open_pages=lambda limit: NpbPages(limit, time.sleep),
            copies=Copies(boto3.client("s3"), bucket) if bucket else None,
            ask_claude=ask_claude,
            alert=alert,
            today=now.astimezone(ZoneInfo("Asia/Tokyo")).date(),
        ),
        event,
    )
