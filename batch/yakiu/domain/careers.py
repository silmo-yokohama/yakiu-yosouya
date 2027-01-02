# 仕様: PRC-materials
# 設計: DAT-careers
"""選手の経歴から、古巣とドラフトの話に使う短い文を作る。"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from yakiu.domain.teams import team_of_club


@dataclass(frozen=True, slots=True)
class ClubYear:
    """1軍の成績がある年と、その年の球団。"""

    season: int
    # 取得元の書き方のまま。「千葉ロッテ」の形
    club: str


@dataclass(frozen=True, slots=True)
class Career:
    """1人の選手の、ドラフトと、年ごとの球団。"""

    player_id: str
    # 「2006年高校生ドラフト1巡」の形。ドラフトを経ていない選手は空の文字
    draft: str
    years: tuple[ClubYear, ...]
    # ページを読んだ日。このあとの年のことは分からない
    read_on: date
    # 読めなかった選手も、読み直す日を決めるために残す。ドラフトと年は空になる
    readable: bool = True


def years_at(career: Career, team: str, season: int) -> str | None:
    """season より前に、その球団の1軍で成績を残した年。続いた年はまとめる。なければ空。

    読んだときにまだいた球団は、次の年からは、いつまでいたか分からない。終わりの年を書かない。
    """
    found = sorted(
        {x.season for x in career.years if x.season < season and team_of_club(x.club) == team}
    )
    runs = _runs(found)
    if not runs:
        return None
    unknown_end = season > career.read_on.year and _stayed(career, team)
    last = f"{runs[-1][0]}年から" if unknown_end else _span(runs[-1])
    return "、".join([*(_span(x) for x in runs[:-1]), last])


def _stayed(career: Career, team: str) -> bool:
    """読んだときに、その球団にいたか。同じ年に2つの球団にいれば、どちらとも決めない。"""
    latest = max((x.season for x in career.years), default=0)
    clubs = {team_of_club(x.club) for x in career.years if x.season == latest}
    # シーズンの前に読むと、その年の成績はまだない
    return clubs == {team} and latest >= career.read_on.year - 1


def _runs(seasons: Iterable[int]) -> list[list[int]]:
    """続いた年ごとに分ける。"""
    runs: list[list[int]] = []
    for season in seasons:
        if runs and runs[-1][-1] == season - 1:
            runs[-1].append(season)
        else:
            runs.append([season])
    return runs


def _span(run: list[int]) -> str:
    return f"{run[0]}年" if len(run) == 1 else f"{run[0]}年から{run[-1]}年まで"
