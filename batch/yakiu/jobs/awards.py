# 仕様: PRC-backfill, PRC-stop
# 設計: ARC-services, DAT-awards
"""前の年までのタイトルと表彰を、年ごとのページから集める。"""

from collections.abc import Callable, Sequence

from yakiu.jobs.backfill import LAST_SEASON
from yakiu.jobs.ingest import Tools
from yakiu.sources.fetch import PageLimitError
from yakiu.sources.npb_awards import LEAGUES, awards_path, read_awards
from yakiu.store.awards import load_awards, save_awards
from yakiu.store.database import Database

# 集める最初の年（PRC-backfill）
FIRST_AWARD_YEAR = 2017
# 新しい年の話ほど使うので、新しい年から読む
AWARD_YEARS: Sequence[int] = range(LAST_SEASON.year, FIRST_AWARD_YEAR - 1, -1)


def collect_awards(
    database: Database, page: Callable[[str], str], years: Sequence[int] = AWARD_YEARS
) -> int:
    """まだ残していない年を集める。今日の枚数に届いたら終わり、残りの年の数を返す。"""
    tools = Tools(database, page, lambda _path, _html: None)
    done = {x.season for x in load_awards(database)}
    left = [x for x in years if x not in done]
    for year in tuple(left):
        try:
            found = [
                award
                for league in LEAGUES
                for award in read_awards(tools.page(awards_path(year, league)), year)
            ]
        except PageLimitError:
            break
        save_awards(database, found)
        left.remove(year)
    return len(left)
