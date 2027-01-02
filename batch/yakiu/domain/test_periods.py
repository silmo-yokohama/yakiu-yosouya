# 仕様: PRC-notes, PRC-writing
import pytest

from yakiu.domain.periods import even_periods, has_only_periods


@pytest.mark.parametrize(
    ("text", "even"),
    [
        ("全治2〜3ヵ月", "全治2か月、3か月"),
        ("全治2〜3日", "全治2日、3日"),
        ("5~6月に復帰", "5月、6月に復帰"),
        ("1~2軍", "1軍、2軍"),
        ("全治2ー3週間", "全治2週間、3週間"),
        *((x, x) for x in ("3-2", "4-3日ハム勝ちや", "3-2日曜", "3-2月曜", "3-2軍配", "3-2週末")),
    ],
)
def test_幅を分けて同じ書き方にそろえる(text: str, even: str) -> None:
    assert even_periods(text) == even


@pytest.mark.parametrize(
    "text", ["2-3-4日", "3-2日ハム戦で死球", "全治2-3日", "2.3日", "5月2", "4勝"]
)
def test_日付と期間と軍のほかの数を見つける(text: str) -> None:
    assert not has_only_periods(text)
