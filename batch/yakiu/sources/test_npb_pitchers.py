# 仕様: PRC-backfill, PRC-trouble
# 設計: DAT-duels
import pytest

from tests.samples import HOME, pitchers_html
from yakiu.domain.duels import YearTotal
from yakiu.sources.npb_pitchers import pitchers_path, read_pitchers
from yakiu.sources.page import PageError


def test_投手の名前と勝ち負けを読む() -> None:
    html = pitchers_html(HOME, ("見本\u3000太郎", 3, 2), ("サンプル", 0, 1))
    assert read_pitchers(html, 2031, HOME) == (
        YearTotal("見本 太郎", 3, 2),
        YearTotal("サンプル", 0, 1),
    )
    assert pitchers_path(2031, "kmm") == "/bis/2031/stats/idp1_kmm.html"


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("2031年度", "2030年度"),
        (HOME, "別の球団"),
        ("勝利", "勝ち"),
        ("<td>3</td>", "<td></td>"),
        ("見本太郎", ""),
    ],
)
def test_ページの形が見本と違えば失敗する(before: str, after: str) -> None:
    html = pitchers_html(HOME, ("見本太郎", 3, 2))
    assert before in html
    with pytest.raises(PageError):
        read_pitchers(html.replace(before, after), 2031, HOME)


def test_投手が1人もいなければ失敗する() -> None:
    with pytest.raises(PageError, match="投手がいない"):
        read_pitchers(pitchers_html(HOME), 2031, HOME)
