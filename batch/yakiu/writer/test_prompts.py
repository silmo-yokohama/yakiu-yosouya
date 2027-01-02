# 仕様: PRC-writing
# 設計: ARC-guards
from yakiu.domain.game import Side
from yakiu.domain.writing import Fact
from yakiu.writer.prompts import request_text


def test_中身が空の見出しは出さない() -> None:
    text = request_text([("試合", "甲と乙"), ("今日の様子", "")], [])
    assert text == "# 試合\n甲と乙"


def test_材料に番号と有利なほうを付ける() -> None:
    assert "- f1: 3勝（有利: ホーム）" in request_text(
        [], [Fact("f1", "3勝", frozenset(), Side.HOME)]
    )
