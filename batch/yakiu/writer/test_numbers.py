# 仕様: PRC-writing, PRC-morning
# 設計: ARC-guards
"""選手も数字も、全部架空。"""

import pytest

from yakiu.domain.periods import DASH_UNITS, PERIOD_UNITS, SCORE_DASHES, has_only_periods
from yakiu.writer.numbers import amounts, unknown_numbers

FACTS = (
    "架空投手 直近3試合で2勝1敗、防御率2.45、打率.298",
    "観客1234人。中6日。12打数4安打。勝つ確率56%",
)


@pytest.mark.parametrize(
    "text",
    [
        "防御率2.45ってなんやねん",
        "防御率２．４５やぞ",
        "直近3試合で2勝1敗や",
        "打率.298",
        "2割9分8厘も打っとる",
        "ほぼ3割やん",
        "12打数で4安打",
        "中6日やし余裕やろ",
        "勝つ確率は56％や",
        "1番打者がカギ",
        "この1試合がすべて",
        "数字のない文",
        "防御率2点台や",
        "5割は超えとる",
        "1,234人",
        "もう一回、一人で投げ切る",
    ],
)
def test_材料にある数字は通す(text: str) -> None:
    assert not unknown_numbers(text, FACTS)


def test_投球回の端数はほかの数の裏付けにしない() -> None:
    facts = ("DeNA戦: 3試合に登板、3勝0敗、19回と3分の2、防御率1.37",)
    assert not unknown_numbers("19回と3分の2で防御率1.37や", facts)
    assert unknown_numbers("2勝しとる。19回と3分の1", facts) == ["2勝", "3分の1"]


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("防御率2.54やぞ", "2.54"),
        ("2敗もしとる", "2敗"),
        ("1勝しかしてへん", "1勝"),
        ("4割打っとる", "4割"),
        ("2割8分", "2割8分"),
        ("6連勝や", "6連勝"),
        ("2勝目と三連敗", "三"),
        ("二位の港町", "二"),
        ("前回三失点", "三"),
        ("十二本も打っとる", "十二"),
        ("防御率3点台", "3点台"),
        ("56ポイント差", "56ポイント"),
        ("あと5点取れる", "5点"),
    ],
)
def test_材料にない数字と言葉の違う数字を見つける(text: str, number: str) -> None:
    assert number in unknown_numbers(text, FACTS)


def test_材料の数に言葉が付いていなければどの言葉でも通す() -> None:
    assert not unknown_numbers("3点取って勝つ", ["得点3"])


def test_間の0を省いた率も読む() -> None:
    assert not unknown_numbers("3割5厘", ["打率.305"])
    assert unknown_numbers("3割5厘", ["打率.350"])


def test_これからの話では回と小さい数を書いてよい() -> None:
    text = "7回に2点取られたら終わり"
    assert not unknown_numbers(text, [], guess=True)
    assert list(unknown_numbers(text, [])) == ["7回", "2点"]
    assert unknown_numbers("13回に4点", [], guess=True)


@pytest.mark.parametrize(
    ("text", "unknown"),
    [
        ("1死満塁や", []),
        ("1アウト満塁や", []),
        ("無死満塁や", ["0死"]),
        ("ノーアウト満塁や", ["0死"]),
        ("ワンアウト満塁や", []),
        ("ツーアウト満塁や", ["2死"]),
        ("二アウト満塁や", ["二"]),
        ("九死に一生や", []),
        ("無死球や", []),
        ("2死満塁や", ["2死"]),
        ("二死満塁や", ["二"]),
        ("1勝や", ["1勝"]),
        ("1死球や", ["1死球"]),
    ],
)
def test_アウトの数をほかの数と取り違えない(text: str, unknown: list[str]) -> None:
    assert unknown_numbers(text, ("DeNAは7回裏に1死満塁としたが無得点",)) == unknown


@pytest.mark.parametrize("text", ["2-3で勝ち", "3-3や", "3連勝中", "2位の港町", "5回まで"])
def test_スコアと日付の数を別の話に使い回せない(text: str) -> None:
    known = ["5月3日。予想 3-2 で港町の勝ち（港町 3点、山里 2点、1点差）"]
    assert unknown_numbers(text, known)
    assert not unknown_numbers("3対2、3点取って2点に抑える", known)


@pytest.mark.parametrize(
    ("reason", "wrong"),
    [
        ("全治3週間の見込み", "3勝しとる"),
        ("全治3週間の見込み", "全治3日"),
        ("全治3カ月", "3連敗"),
        ("全治3ヵ月", "3勝しとる"),
        ("3週で復帰", "3勝しとる"),
        ("2軍で調整", "2連勝"),
        ("全治2〜3週間", "2勝"),
        ("全治2-3週間", "2-3で負け"),
        ("全治2ー3週間", "2-3で負け"),
        ("全治2〜3日", "2勝"),
        ("5〜6月に復帰", "5勝"),
        ("1〜2軍を行き来", "1勝"),
    ],
)
def test_離脱の理由にある期間の数を別の話に使わせない(reason: str, wrong: str) -> None:
    assert unknown_numbers(wrong, [reason])
    assert not unknown_numbers(f"{reason}やて", [reason])


@pytest.mark.parametrize("dash", [*SCORE_DASHES, "〜", "~"])
@pytest.mark.parametrize("unit", [*PERIOD_UNITS, "ヵ月"])
def test_受け取ってよい幅の数には必ず期間の言葉が付く(dash: str, unit: str) -> None:
    fact = f"2{dash}3{unit}"
    if dash not in SCORE_DASHES or unit in {*DASH_UNITS, "ヵ月"}:
        assert has_only_periods(fact)
        assert all(x.unit for x in amounts(fact))
        assert unknown_numbers("2-3", [fact])
    else:
        # スコアと見分けられないので、受け取らない
        assert not has_only_periods(fact)


@pytest.mark.parametrize(
    "after", ["日ハム勝ちや", "日曜", "日本ハム", "月曜", "軍配", "週末", "年"]
)
def test_スコアの後ろの言葉を日付と見てスコアを見逃さない(after: str) -> None:
    known = ["前の登板から中4日", "5月3日。予想 3-2", "4月、3月、4軍、3軍、4週、3週、4年、3年"]
    assert unknown_numbers(f"4-3{after}", known) == ["4-3"]
    assert not unknown_numbers(f"3-2{after}", known)


@pytest.mark.parametrize("month", ["か月", "カ月", "ヵ月", "ヶ月", "ケ月", "箇月"])
def test_か月の書き方が違っても同じ期間と見る(month: str) -> None:
    assert not unknown_numbers("3か月", [f"全治3{month}"])


def test_率を別の言葉の数に書き替えさせない() -> None:
    assert unknown_numbers("3勝しとる", ["防御率3.00"])


def test_割の形の材料とも突き合わせる() -> None:
    assert not unknown_numbers("2割9分", ["得点圏 2割9分8厘"])


def test_印が逆の数を見つける() -> None:
    assert unknown_numbers("得失点差+12点", ["得失点差−12点"])
    assert not unknown_numbers("得失点差-12点、12点も負けとる", ["得失点差−12点"])
