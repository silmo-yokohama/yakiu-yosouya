# 仕様: PRC-backfill, PRC-trouble
# 設計: DAT-awards
import pytest

from tests.samples import award_html, awards_html
from yakiu.domain.awards import Award
from yakiu.sources.npb_awards import awards_path, read_awards
from yakiu.sources.page import PageError


def test_選手と賞と添え書きを読む() -> None:
    html = awards_html(
        2031,
        award_html("7", "首位打者賞", "打率 .333", "初受賞"),
        award_html("8", "功労賞"),
    )
    assert read_awards(html, 2031) == (
        Award(2031, "7", "首位打者賞", "打率 .333、初受賞", 1),
        Award(2031, "8", "功労賞", place=2),
    )
    assert awards_path(2031, "cl") == "/award/2031/cl.html"


@pytest.mark.parametrize(
    ("before", "after"),
    [("2031年度", "2030年度"), ("/bis/players/", "/players/"), ("首位打者賞", ""), ("h6", "p")],
)
def test_ページの形が見本と違えば失敗する(before: str, after: str) -> None:
    html = awards_html(2031, award_html("7", "首位打者賞"))
    assert before in html
    with pytest.raises(PageError):
        read_awards(html.replace(before, after), 2031)
