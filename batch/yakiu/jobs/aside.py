# 仕様: PRC-backfill, PRC-trouble
# 設計: ARC-services
"""話に使うだけの記録を集める。読めなくても、試合の記録と予想は止めない。"""

from collections.abc import Callable

from yakiu.jobs.backfill import SeasonError
from yakiu.sources.page import PageError


def take_aside(take: Callable[[], int], tell: Callable[[str], None]) -> int | None:
    """take は残りの年の数を返す。ページの形が違って読めなければ、わけを知らせて空を返す。"""
    try:
        return take()
    except (PageError, SeasonError) as error:
        tell(str(error))
        return None
