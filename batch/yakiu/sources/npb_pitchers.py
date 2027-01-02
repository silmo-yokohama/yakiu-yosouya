# 仕様: PRC-backfill, PRC-trouble
# 設計: DAT-duels
"""NPB公式の「球団別の個人投手成績」のページ（1年ごと）から、勝ち負けの数を読む。"""

from unicodedata import normalize

from yakiu.domain.duels import YearTotal
from yakiu.sources.page import Node, PageError, number, parse

COLUMNS = ["選手", "登板", "勝利", "敗北"]
# 左投げの印
LEFT = "*"


def pitchers_path(season: int, team: str) -> str:
    return f"/bis/{season}/stats/idp1_{team}.html"


def read_pitchers(html: str, season: int, team_name: str) -> tuple[YearTotal, ...]:
    """team_name は、球団の正式名。違う年や球団のページなら失敗する。"""
    page = parse(html)
    title = _even(f"{season}年度{team_name}")
    if not any(_even(x.tight()) == title for x in page.find_all("h3")):
        message = f"{season}年の、頼んだ球団の投手成績ではない"
        raise PageError(message)
    tables = [x for x in page.find_all("table") if _heads(x)[: len(COLUMNS)] == COLUMNS]
    if len(tables) != 1:
        message = "投手成績の表の見出しが違う"
        raise PageError(message)
    rows = [x.cells() for x in tables[0].find_all("tr")]
    found = tuple(_total(x) for x in rows if x and x[0].tag == "td")
    if not found:
        message = "投手成績の表に、投手がいない"
        raise PageError(message)
    return found


def _even(text: str) -> str:
    """全角と半角の英字をそろえる。"""
    return normalize("NFKC", text)


def _heads(table: Node) -> list[str]:
    rows = table.find_all("tr")
    return [x.tight() for x in rows[0].cells()] if rows else []


def _total(cells: list[Node]) -> YearTotal:
    if len(cells) < len(COLUMNS):
        message = "投手成績の行の形が違う"
        raise PageError(message)
    name = cells[0].text().removeprefix(LEFT).strip()
    if not name:
        message = "投手成績に、名前のない行がある"
        raise PageError(message)
    return YearTotal(name, number(cells[2].tight(), "勝利"), number(cells[3].tight(), "敗北"))
