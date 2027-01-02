# 仕様: PRC-stop
# 設計: ARC-guards
from yakiu.domain.source import Source
from yakiu.domain.writing import Fact, sources_of

NPB = Fact("f1", "3連勝", frozenset({Source.NPB}))
BASEMENT = Fact("f2", "指標", frozenset({Source.BASEMENT}))


def test_根拠にした材料の取得元だけを付ける() -> None:
    assert sources_of([NPB, BASEMENT], ["f2"]) == {Source.BASEMENT}


def test_根拠を挙げていない文には全部の取得元を付ける() -> None:
    assert sources_of([NPB, BASEMENT], []) == {Source.NPB, Source.BASEMENT}
