# 仕様: PRC-writing, PRC-stop
# 設計: ARC-guards, ARC-notes
import pytest

from yakiu.domain.source import Source
from yakiu.domain.writing import Fact
from yakiu.writer.check import Fix, Uncited, add_cites, apply_fixes, number_problems
from yakiu.writer.style import Passage

FACTS = [Fact(x, text, frozenset({Source.NPB})) for x, text in (("f1", "3勝"), ("f2", "5勝"))]


def test_ほかの材料の数字と偶然合っても通さない() -> None:
    assert number_problems([Passage("x", "5勝や", ("f1",))], FACTS, [])
    assert not number_problems([Passage("x", "5勝や", ("f2",))], FACTS, [])


def test_挙げ忘れはある番号だけを足す() -> None:
    (found,) = add_cites([Passage("x", "a", ("f1",))], [Uncited("x", ("f2", "f9"))], {"f1", "f2"})
    assert found.cited == ("f1", "f2")


def test_根拠を挙げていない文には足さない() -> None:
    # 足すと、全部の取得元ではなく、足した分だけの取得元になり、止めても文が残る
    (found,) = add_cites([Passage("x", "a")], [Uncited("x", ("f2",))], {"f2"})
    assert not found.cited
    assert found.missed == ("f2",)


@pytest.mark.parametrize("before", ["", "や", "ない"])
def test_場所が1つに決まらない直しは当てない(before: str) -> None:
    passage = Passage("x", "勝つや\n打つや")
    assert apply_fixes([passage], [Fix("x", before, "わ")])[0] == (passage,)
    assert len(apply_fixes([passage], [Fix("x", before, "わ")])[1]) == 1
