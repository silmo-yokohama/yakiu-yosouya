# 仕様: PRC-backfill, PRC-trouble
# 設計: DAT-awards
"""NPB公式の「表彰選手」のページ（1年、1リーグごと）から、選手と賞を読む。"""

from yakiu.domain.awards import Award
from yakiu.sources.npb_paths import read_player_path
from yakiu.sources.page import Node, PageError, parse

# ページの住所に入る、リーグの名前
LEAGUES = ("cl", "pl")
# 選手の名前の下の、球団の名前。賞の添え書きではない
TEAM = "team"


def awards_path(season: int, league: str) -> str:
    return f"/award/{season}/{league}.html"


def read_awards(html: str, season: int) -> tuple[Award, ...]:
    """選手のページへのリンクがない人（監督など）は、選手と結べないので読まない。"""
    page = parse(html)
    if not any(x.tight().startswith(f"{season}年度表彰選手") for x in page.find_all("h3")):
        message = f"{season}年の表彰選手のページではない"
        raise PageError(message)
    found: list[Award] = []
    for link in page.find_all("a"):
        titles = link.find_all("h6")
        if titles:
            found.append(_award(link, titles[0].tight(), season, len(found) + 1))
    if not found:
        message = f"{season}年の表彰選手が1人もいない"
        raise PageError(message)
    return tuple(found)


def _award(link: Node, title: str, season: int, place: int) -> Award:
    path = link.attrs.get("href", "").removeprefix("https://npb.jp")
    player = read_player_path(path)
    if not player or not title:
        message = f"{season}年の表彰選手の、選手か賞を読めない"
        raise PageError(message)
    details = [
        x.text()
        for x in link.one("dl").children
        if isinstance(x, Node) and x.tag != "dt" and TEAM not in x.attrs.get("class", "").split()
    ]
    return Award(season, player, title, "、".join(x for x in details if x), place)
