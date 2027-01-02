# 仕様: PRC-writing, PRC-pick, OVW-promises
# 設計: ARC-guards, ARC-notes
"""文の長さと口調のうち、機械で見分けられる決まりを確かめる。残りは、確かめ役の AI が見る。"""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum

# 60字くらいまで、を少し超えても通す
FAN_LIMIT = 70
# 理屈から予想まで
PREDICTION_LIMIT = 800
RESULT_LIMIT = 500
COMMENT_LIMIT = 80
EXTRA_LIMIT = 80
# この行数までは、語尾が続いても数えない
_FEW_LINES = 4
_YADE_SHARE = 3
# 「草野」のような名前は数えない
_KUSA = re.compile(r"草(?=$|[\s!！?？…、。wｗ]|生え|や|すぎ|不可避)")
# 「ドミンゴ」のような名前は数えない
_NGO = re.compile(r"(?<![ァ-ヴー])ンゴ")
_SAN = re.compile(r"(?<![客父母兄姉皆])(?<=[一-龥ァ-ヴー])さん")
# 書かない言葉と、その理由
_BANNED = {
    "反省": "反省の話は画面に出さない",
    "オッズ": "賭けの話を書かない",
    "馬券": "賭けの話を書かない",
    "車券": "賭けの話を書かない",
    "<": "HTML の記号は使わない",
    ">": "HTML の記号は使わない",
}


class Miss(StrEnum):
    """直す所の種類。数字の合わない回に数えるかも、これで決まる。"""

    NUMBER = "数字が根拠の材料にない"
    UNKNOWN_FACT = "ない材料を根拠にした"
    MISMATCH = "確かめ役が見つけた食い違い"
    LENGTH = "長さ"
    EMPTY = "空の所"
    WORD = "使わない言葉"
    ENDING = "語尾と草の数"
    MARK = "色の印"
    PICK = "勝敗とスコアの決め方"
    EVIDENCE = "理由と図の根拠"
    REPEATED = "理屈の使い回し"
    DECIDED = "早まった決まり"
    UNFIXED = "当てられなかった口調の直し"


@dataclass(frozen=True, slots=True)
class Problem:
    """文の直す所。text は、書いた AI に伝える。"""

    miss: Miss
    text: str


@dataclass(frozen=True, slots=True)
class Passage:
    """確かめる文の1つ。"""

    place: str
    text: str
    # 根拠にした材料の番号
    cited: tuple[str, ...] = ()
    # 根拠を1つも挙げていない文で、確かめ役が見つけた材料。取得元には数えない
    missed: tuple[str, ...] = ()
    limit: int | None = None
    # これからの話をする文
    guess: bool = False
    # *で囲んだ所* に色を引ける文
    marks: bool = False


def length(text: str) -> int:
    """空白、改行、色の印を除いた字数。"""
    return len(re.sub(r"[\s*]", "", text))


def tidy(text: str) -> str:
    """句点を改行に直す。口調の決まりのうち、意味を変えずに直せるのはこれだけ。"""
    lines = (line.strip() for line in re.sub(r"。(?![」』）)])", "。\n", text).split("\n"))
    joined = "\n".join(line.replace("。", "") for line in lines)
    return re.sub(r"\n{3,}", "\n\n", joined).strip()


def style_problems(passages: Sequence[Passage]) -> tuple[Problem, ...]:
    """1試合ぶんの文をまとめて見る。"""
    return (*(x for one in passages for x in _one(one)), *_all(passages))


def _one(passage: Passage) -> Iterator[Problem]:
    text = passage.text
    if not text.strip():
        yield Problem(Miss.EMPTY, f"{passage.place}: 文がない")
    if passage.limit is not None and length(text) > passage.limit:
        yield Problem(
            Miss.LENGTH, f"{passage.place}: {length(text)}字ある。{passage.limit}字までにする"
        )
    for word, reason in _BANNED.items():
        if word in text:
            yield Problem(Miss.WORD, f"{passage.place}: 「{word}」がある。{reason}")
    if _NGO.search(text):
        yield Problem(Miss.WORD, f"{passage.place}: 「ンゴ」は使わない")
    if _SAN.search(text):
        yield Problem(Miss.WORD, f"{passage.place}: 選手を「さん」付けで呼んでいる")
    if not passage.marks and "*" in text:
        yield Problem(Miss.MARK, f"{passage.place}: 色の印（*）は使えない")
    if any(line.count("*") % 2 for line in text.split("\n")):
        yield Problem(Miss.MARK, f"{passage.place}: 色の印（*）が、1行の中で閉じていない")


def _all(passages: Sequence[Passage]) -> Iterator[Problem]:
    lines = [line.rstrip("*") for x in passages for line in x.text.split("\n") if line.strip()]
    if len(lines) > _FEW_LINES:
        endings = sum(line.endswith("やで") for line in lines)
        if endings * _YADE_SHARE > len(lines):
            text = f"全体: {len(lines)}行のうち{endings}行が「やで」で終わっている。語尾を混ぜる"
            yield Problem(Miss.ENDING, text)
    if sum(len(_KUSA.findall(x.text)) for x in passages) > 1:
        yield Problem(Miss.ENDING, "全体: 「草」は1試合に1回まで")
