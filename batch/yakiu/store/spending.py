# 仕様: PRC-budget
# 設計: DAT-spending, ARC-guards
"""AI の文に使った額の帳簿。"""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta

from yakiu.domain.spend import LIMITS, Call, Level, Limits, Spent, level_of
from yakiu.domain.usage import Place
from yakiu.store.database import Database, transaction


@dataclass(frozen=True, slots=True)
class SpendingBook:
    """本番と検証環境は、データベースごと分かれているので、帳簿も別になる。"""

    database: Database
    limits: Limits
    # 世界標準時の日付。Claude API の月の上限が、世界標準時の1日に戻るため
    today: date

    def level(self) -> Level:
        return level_of(spent_in_month(self.database, self.today), self.limits)

    def record(self, call: Call) -> None:
        tokens = call.tokens
        with transaction(self.database) as cursor:
            cursor.execute(
                "INSERT INTO ai_usage (entry_id, used_on, purpose, model, fresh_tokens, "
                "cache_write_tokens, cached_tokens, output_tokens, cost) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (entry_id) DO UPDATE SET fresh_tokens = excluded.fresh_tokens, "
                "cache_write_tokens = excluded.cache_write_tokens, "
                "cached_tokens = excluded.cached_tokens, "
                "output_tokens = excluded.output_tokens, cost = excluded.cost",
                (
                    *(call.entry_id, self.today, call.purpose, call.model),
                    *(tokens.fresh, tokens.cache_write, tokens.cached, tokens.output, call.cost),
                ),
            )


def book_for(database: Database, here: Place, today: date) -> SpendingBook:
    return SpendingBook(database, LIMITS[here], today)


def spent_in_month(database: Database, today: date) -> Spent:
    """その月に使った額。半分の日までの額も分けて返す。"""
    first = today.replace(day=1)
    days = monthrange(today.year, today.month)[1]
    half = first + timedelta(days=days // 2)
    with transaction(database) as cursor:
        cursor.execute(
            "SELECT used_on, cost FROM ai_usage WHERE used_on >= %s AND used_on < %s",
            (first, first + timedelta(days=days)),
        )
        rows = cursor.fetchall()
    total = first_half = 0
    for used_on, cost in rows:
        # 読めない額を0と数えると、止める線が消える
        if not isinstance(cost, int) or not isinstance(used_on, date):
            message = "使った額か日付を読めない"
            raise TypeError(message)
        total += cost
        first_half += cost if used_on < half else 0
    return Spent(total, first_half)
