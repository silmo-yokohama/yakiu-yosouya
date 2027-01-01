# 設計: ARC-services
"""Aurora DSQL へのつなぎ方。鍵は置かず、すぐ切れる合札を Lambda の役割で作る。"""

from pathlib import Path
from typing import TYPE_CHECKING, cast

import botocore
import psycopg

from yakiu.store.database import Database

if TYPE_CHECKING:
    from types_boto3_dsql import AuroraDSQLClient

# psycopg に入っている部品は、動かす場所ごとに違う認証局の一覧を見つけられない。
# いつも一緒に入る botocore の一覧を使う
AUTHORITIES = Path(botocore.__file__).with_name("cacert.pem")


def connect(dsql: "AuroraDSQLClient", cluster_id: str, region: str) -> Database:
    host = f"{cluster_id}.dsql.{region}.on.aws"
    connection = psycopg.connect(
        host=host,
        dbname="postgres",
        user="admin",
        # 型の一覧には、合札を作る呼び方が載っていない
        password=dsql.generate_db_connect_admin_auth_token(  # type: ignore[attr-defined]
            Hostname=host, Region=region
        ),
        sslmode="verify-full",
        sslrootcert=str(AUTHORITIES),
    )
    # psycopg は文を型で狭く受け取るが、呼び方は DB-API と同じ
    return cast("Database", connection)
