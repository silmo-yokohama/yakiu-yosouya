# 仕様: PRC-materials
# 設計: DAT-plays
import pytest

from yakiu.domain.game import HITS, NOT_AT_BAT, WALKS, Kind
from yakiu.domain.pairing import RecordError, UnknownResultError
from yakiu.sources.npb_result import read_result

# 書き方、結果、方向、打点、打数に数えるか、安打か
WORDS = [
    ("左安", Kind.SINGLE, "左", 0, True, True),
    ("中前安①", Kind.SINGLE, "中", 1, True, True),
    ("二越安", Kind.SINGLE, "二", 0, True, True),
    ("三バ安", Kind.SINGLE, "三", 0, True, True),
    ("左線２②", Kind.DOUBLE, "左線", 2, True, True),
    ("中越２", Kind.DOUBLE, "中", 0, True, True),
    ("右線３", Kind.TRIPLE, "右線", 0, True, True),
    ("右越３③", Kind.TRIPLE, "右", 3, True, True),
    ("左中本", Kind.HOME_RUN, "左中", 0, True, True),
    ("右越本④", Kind.HOME_RUN, "右", 4, True, True),
    ("遊ゴロ", Kind.GROUND_OUT, "遊", 0, True, False),
    ("右飛", Kind.FLY_OUT, "右", 0, True, False),
    ("捕邪飛", Kind.FLY_OUT, "捕", 0, True, False),
    ("一直", Kind.LINE_OUT, "一", 0, True, False),
    ("二併打", Kind.DOUBLE_PLAY, "二", 0, True, False),
    ("三ゴ失", Kind.ERROR, "三", 0, True, False),
    ("中飛失", Kind.ERROR, "中", 0, True, False),
    ("投野選", Kind.FIELDERS_CHOICE, "投", 0, True, False),
    ("投犠打", Kind.SAC_BUNT, "投", 0, False, False),
    ("捕犠失", Kind.SAC_BUNT_ERROR, "捕", 0, False, False),
    ("一犠野", Kind.SAC_BUNT_CHOICE, "一", 0, False, False),
    ("左犠飛①", Kind.SAC_FLY, "左", 1, False, False),
    ("一邪直", Kind.LINE_OUT, "一", 0, True, False),
    ("三振", Kind.STRIKEOUT, "", 0, True, False),
    ("振逃", Kind.STRIKEOUT, "", 0, True, False),
    ("四球①", Kind.WALK, "", 1, False, False),
    ("敬遠四", Kind.INTENTIONAL_WALK, "", 0, False, False),
    ("死球", Kind.HIT_BY_PITCH, "", 0, False, False),
]


@pytest.mark.parametrize("word", WORDS, ids=lambda word: word[0])
def test_打席の結果を読む(word: tuple[str, Kind, str, int, bool, bool]) -> None:
    text, kind, where, rbi, at_bat, hit = word
    assert read_result(text) == (kind, where, rbi)
    assert (kind not in NOT_AT_BAT, kind in HITS) == (at_bat, hit)


def test_全部の種類の結果を確かめてある() -> None:
    assert {kind for _, kind, *_ in WORDS} == set(Kind)
    assert {Kind.WALK, Kind.INTENTIONAL_WALK} == WALKS


@pytest.mark.parametrize("text", ["", "左", "①", "見本", "左見本", "三振安", "左安①②"])
def test_知らない書き方は失敗する(text: str) -> None:
    with pytest.raises(RecordError):
        read_result(text)


def test_知らない書き方は10文字までしか持ち出さない() -> None:
    with pytest.raises(UnknownResultError) as caught:
        read_result("見本の長い書き方がここに続く")
    assert caught.value.word == "見本の長い書き方がこ"
