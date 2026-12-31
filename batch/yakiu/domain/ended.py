# 仕様: PRC-replay, PRC-results
# 設計: DAT-games
"""試合の記録を、どの日の朝から使ってよいか。"""

from datetime import date, datetime, timedelta

from yakiu.domain.game import Status

# 次の日のこの時刻より前に取った試合は、前の夜に終わったと見る。
# 続きの試合は午後に始まるため（DAT-games）
LAST_NIGHT_UNTIL_HOUR = 12


def ended_on(game_date: date, now: datetime, before: Status) -> date:
    """終わった日。前の夜に終わったと言い切れなければ、取り込んだ日にする。

    早い日に決めると、過去の日を動かし直したときに、まだ出ていない結果が混ざるため。
    now は日本の時刻、before は取り込む前の状態。
    """
    next_morning = now.date() == game_date + timedelta(days=1) and now.hour < LAST_NIGHT_UNTIL_HOUR
    if before is Status.SCHEDULED and next_morning:
        return game_date
    return now.date()
