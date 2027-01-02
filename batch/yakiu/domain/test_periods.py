# 仕様: PRC-notes, PRC-writing
import pytest

from yakiu.domain.periods import even_periods, has_only_periods


@pytest.mark.parametrize(
    ("text", "even"),
    [
        ("全治2〜3ヵ月", "全治2か月、3か月"),
        ("全治2-3日", "全治2日、3日"),
        ("5ー6月に復帰", "5月、6月に復帰"),
        ("1~2軍", "1軍、2軍"),
        ("3-2日本ハムの勝ち", "3-2日本ハムの勝ち"),
        ("3-2", "3-2"),
    ],
)
def test_幅を分けて同じ書き方にそろえる(text: str, even: str) -> None:
    assert even_periods(text) == even


@pytest.mark.parametrize("text", ["2-3-4日", "3-2日本ハム戦で負傷", "2.3日", "5月2", "4勝"])
def test_日付と期間と軍のほかの数を見つける(text: str) -> None:
    assert not has_only_periods(text)
