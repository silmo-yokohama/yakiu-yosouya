# 仕様: PRC-materials
# 設計: DAT-moves
import pytest

from tests.samples import DAY, HOME, TEAMS, moves_box, moves_html
from yakiu.domain.game import MoveKind
from yakiu.sources.npb_moves import moves_path, read_moves
from yakiu.sources.page import PageError


def test_登録と抹消を読む() -> None:
    html = moves_html(
        DAY,
        moves_box("出場選手登録", "見本 太郎", 1),
        moves_box("出場選手登録抹消", "見本 次郎", 2),
    )
    found = read_moves(html, DAY, teams=TEAMS)
    assert [(x.kind, x.team, x.player_id, x.name, x.position) for x in found] == [
        (MoveKind.REGISTERED, "kmm", "1", "見本 太郎", "投手"),
        (MoveKind.REMOVED, "kmm", "2", "見本 次郎", "投手"),
    ]
    assert moves_path(DAY) == "/announcement/roster/roster_0503.html"


def test_1件もない日は空になる() -> None:
    assert read_moves(moves_html(DAY), DAY, teams=TEAMS) == ()


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("2031年", "2030年"),
        ("出場選手登録</h5>", "その他</h5>"),
        (HOME, "他"),
        ("/bis/", "/x/"),
        ("half_inner_wrap", "box"),
    ],
)
def test_ページの形が見本と違えば失敗する(before: str, after: str) -> None:
    html = moves_html(DAY, moves_box("出場選手登録", "見本 太郎", 1))
    assert before in html
    with pytest.raises(PageError):
        read_moves(html.replace(before, after), DAY, teams=TEAMS)
