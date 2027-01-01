# 仕様: PRC-replay, PRC-estimate, PRC-lineup, PRC-dh
# 設計: DAT-games, DAT-moves
"""終わったシーズンを動かし直し、計算の当たりを数字で出す。

AI が手で動かす。try_season に、読むデータベースと期間を渡す。取得元のページは読まない。
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType

from yakiu.domain.dh import dh_uplift
from yakiu.domain.forecast import SPEC_SETTINGS, Settings
from yakiu.domain.season import COUNTED
from yakiu.domain.teams import LEAGUE_OF
from yakiu.domain.trial import (
    NO_EXTRAS,
    Extras,
    LineupSummary,
    Span,
    Summary,
    run_lineup_trial,
    run_trial,
    summarize,
)
from yakiu.store.database import Database
from yakiu.store.games import finished_between
from yakiu.store.notices import moves_between


@dataclass(frozen=True, slots=True)
class Report:
    """確かめの結果。"""

    # 渡した計算の決め方ごとの、勝敗の当たりと点の誤差
    by_settings: Mapping[str, Summary]
    lineup: LineupSummary
    # セ・リーグに指名打者が入ったときに、得点に掛ける数
    dh_uplift: float


def try_season(
    database: Database,
    season: Span,
    first: date,
    settings: Mapping[str, Settings] = MappingProxyType({"失点率で代用": SPEC_SETTINGS}),
    extras: Extras = NO_EXTRAS,
) -> Report:
    """season は開幕の日から、全日程が終わった次の日まで。first の日の試合から数える。

    settings に FIP- を渡さないと、先発の力は失点率で代える。first より前の試合は、材料にだけ使う。
    クライマックスシリーズと日本シリーズは数えない。
    """
    counted = Span(first, season.until)
    games = [
        x
        for x in finished_between(database, season.first, season.until)
        if x.competition in COUNTED
    ]
    moves = moves_between(database, season.first, season.until)
    return Report(
        by_settings={
            name: summarize(run_trial(games, counted, LEAGUE_OF, one, extras))
            for name, one in settings.items()
        },
        lineup=run_lineup_trial(games, moves, counted, LEAGUE_OF),
        dh_uplift=dh_uplift(games, LEAGUE_OF),
    )
