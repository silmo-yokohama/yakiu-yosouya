# 仕様: PRC-materials, PRC-trouble
# 設計: DAT-careers
"""NPB公式の選手のページから、ドラフトと、年ごとの球団だけを読む。"""

from datetime import date
from unicodedata import normalize

from yakiu.domain.careers import Career, ClubYear
from yakiu.sources.page import Node, PageError, number, parse

# 選手の紹介の表の、ドラフトの行の見出し
DRAFT = "ドラフト"
# 投手成績と打撃成績の表。投手には両方ある
TABLES = ("tablefix_p", "tablefix_b")


def read_player(html: str, player_id: str, today: date) -> Career:
    """1軍の成績がない選手は、年が空になる。"""
    page = parse(html)
    drafts = [
        cells[1].text()
        for cells in (x.cells() for x in page.one("section", id_="pc_bio").find_all("tr"))
        if [x.tag for x in cells] == ["th", "td"] and cells[0].tight() == DRAFT
    ]
    if len(drafts) != 1:
        message = "選手のページに、ドラフトの行がない"
        raise PageError(message)
    years = {
        _year(row)
        for id_ in TABLES
        for table in page.find_all("table", id_=id_)
        for row in table.find_all("tr", class_="registerStats")
    }
    ordered = sorted(years, key=lambda x: (x.season, x.club))
    return Career(player_id, drafts[0], tuple(ordered), today)


def _year(row: Node) -> ClubYear:
    # 英字が全角のこともあるので、球団の正式名と同じ半角にそろえる
    club = normalize("NFKC", row.one("td", class_="team").tight())
    if not club:
        message = "年ごとの成績に、球団のない行がある"
        raise PageError(message)
    return ClubYear(number(row.one("td", class_="year").tight(), "年度"), club)
