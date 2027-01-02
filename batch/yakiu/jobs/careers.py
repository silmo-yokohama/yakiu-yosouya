# 仕様: PRC-materials, PRC-stop
# 設計: ARC-services, DAT-careers
"""試合に出る選手の経歴を、初めて出る日に1回だけ読んで残す。まとめ読みはしない。"""

from collections.abc import Callable, Iterable
from datetime import date

from yakiu.jobs.ingest import Tools
from yakiu.sources.fetch import PageLimitError
from yakiu.sources.npb_paths import player_path
from yakiu.sources.npb_players import read_player
from yakiu.sources.page import PageError
from yakiu.store.careers import load_careers, save_career
from yakiu.store.database import Database

# 1日に読む人数（PRC-materials）
PLAYERS_A_DAY = 20


def collect_careers(
    database: Database,
    open_pages: Callable[[int], Callable[[str], str]],
    players: Iterable[str],
    today: date,
    tell: Callable[[str], None],
) -> int:
    """players は、先に読みたい順。形の違うページは、知らせて次へ進む。残りの人数を返す。"""
    known = load_careers(database)
    room = PLAYERS_A_DAY - sum(x.read_on == today for x in known.values())
    # 生年月日なども載るページなので、写しは残さない
    tools = Tools(database, open_pages(max(room, 0)), lambda _path, _html: None)
    left = [x for x in dict.fromkeys(players) if x not in known]
    done = 0
    for player_id in left:
        try:
            found = read_player(tools.page(player_path(player_id)), player_id, today)
        except PageLimitError:
            break
        except PageError as error:
            tell(f"{player_id}: {error}")
            continue
        save_career(database, found)
        done += 1
    return len(left) - done
