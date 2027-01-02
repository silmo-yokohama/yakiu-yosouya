# 仕様: PRC-materials, PRC-stop
# 設計: ARC-services, DAT-careers
"""試合に出る選手の経歴を、初めて出る日に1回だけ読んで残す。まとめ読みはしない。"""

from collections.abc import Callable, Iterable
from datetime import date, timedelta

from yakiu.domain.careers import Career
from yakiu.jobs.ingest import Tools
from yakiu.sources.fetch import FetchError, PageLimitError
from yakiu.sources.npb_paths import player_path
from yakiu.sources.npb_players import read_player
from yakiu.sources.page import PageError
from yakiu.store.careers import load_careers, save_career
from yakiu.store.database import Database

# 1日に読む人数（PRC-materials）
PLAYERS_A_DAY = 20
# 読めなかった選手を、もう一度読むまでの日数
RETRY_DAYS = 7
NOT_FOUND = 404


def collect_careers(
    database: Database,
    open_pages: Callable[[int], Callable[[str], str]],
    players: Iterable[str],
    today: date,
    tell: Callable[[str], None],
) -> int:
    """players は、先に読みたい順。読み残した人数を返す。

    ページがないか形が違う選手は、知らせて次へ進む。断られたか、つながらなければ、そこで止める。
    """
    known = load_careers(database)
    room = PLAYERS_A_DAY - sum(x.read_on == today for x in known.values())
    # 生年月日なども載るページなので、写しは残さない
    tools = Tools(database, open_pages(max(room, 0)), lambda _path, _html: None)
    left = [x for x in dict.fromkeys(players) if _wanted(known.get(x), today)]
    for done, player_id in enumerate(left):
        try:
            found = read_player(tools.page(player_path(player_id)), player_id, today)
        except PageLimitError:
            return len(left) - done
        except (PageError, FetchError) as error:
            if isinstance(error, FetchError) and error.status != NOT_FOUND:
                raise
            tell(f"{player_id}: {error}")
            found = Career(player_id, "", (), today, readable=False)
        save_career(database, found)
    return 0


def _wanted(known: Career | None, today: date) -> bool:
    if known is None:
        return True
    return not known.readable and known.read_on <= today - timedelta(days=RETRY_DAYS)
