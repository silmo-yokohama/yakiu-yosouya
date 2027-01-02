# 仕様: PRC-writing, SCR-game, SCR-charts
# 設計: ARC-guards
"""AI に渡す材料と、確かめの済んだ文の形。画面が読む形（src/domain/site.ts）とそろえる。"""

from collections.abc import Sequence
from dataclasses import dataclass

from yakiu.domain.estimate import Material
from yakiu.domain.game import Side
from yakiu.domain.notes import Link
from yakiu.domain.pick import Pick
from yakiu.domain.source import Source


@dataclass(frozen=True, slots=True)
class Bar:
    """棒の1本。value は0以上。"""

    label: str
    value: float
    text: str
    highlight: bool = False


@dataclass(frozen=True, slots=True)
class BarGroup:
    title: str
    rows: tuple[Bar, ...]


@dataclass(frozen=True, slots=True)
class Bars:
    groups: tuple[BarGroup, ...]
    kind: str = "bars"


@dataclass(frozen=True, slots=True)
class HitRow:
    label: str
    at_bats: int
    hits: int


@dataclass(frozen=True, slots=True)
class Hits:
    """打数と安打の並び。"""

    title: str
    rows: tuple[HitRow, ...]
    note: str = ""
    kind: str = "hits"


@dataclass(frozen=True, slots=True)
class RecordRow:
    label: str
    wins: int
    losses: int
    draws: int


@dataclass(frozen=True, slots=True)
class Records:
    """勝ち、負け、引き分けの並び。"""

    title: str
    rows: tuple[RecordRow, ...]
    kind: str = "record"


@dataclass(frozen=True, slots=True)
class Stat:
    """数字1つを大きく出す。"""

    title: str
    value: str
    note: str = ""
    kind: str = "stat"


# 負の数が出る折れ線（site.ts の line）は、使う材料がないので持たない。
# 図の数字はプログラムが入れる。
# AI は、どの材料の図を使うかだけを選ぶ（SCR-charts）
type Figure = Bars | Hits | Records | Stat


@dataclass(frozen=True, slots=True)
class Fact:
    """AI に渡す材料の1つ。文に出してよい数字は、ここに書いたものだけ。"""

    fact_id: str
    text: str
    sources: frozenset[Source]
    # 有利になるほう。どちらとも言えなければ空
    favors: Side | None = None
    figure: Figure | None = None
    # 材料ごとの有利不利（SCR-game）の、どの行に出すか。どこにも出さなければ空
    material: Material | None = None
    # 報道で調べた因縁の出典。プログラムの数字から作った材料では空
    links: tuple[Link, ...] = ()


@dataclass(frozen=True, slots=True)
class Line:
    """予想屋かファンの文。sources は、使った数字の取得元。止めると、この文も消える。"""

    text: str
    sources: frozenset[Source]


@dataclass(frozen=True, slots=True)
class Reason:
    favors: Side | None
    title: str
    note: str
    sources: frozenset[Source]


@dataclass(frozen=True, slots=True)
class Section:
    title: str
    body: str
    figure: Figure | None
    sources: frozenset[Source]


@dataclass(frozen=True, slots=True)
class Told:
    """文に使った因縁と、その出典。"""

    text: str
    links: tuple[Link, ...]


@dataclass(frozen=True, slots=True)
class PredictionWriting:
    """試合前の文。"""

    # 理屈の名前。画面には出さず、同じ理屈を続けて使わないために残す
    theory: str
    teaser: Line
    say: Line
    reasons: tuple[Reason, ...]
    sections: tuple[Section, ...]
    closing: Line
    risk: Line
    fan_home: Line
    fan_visitor: Line
    # 強がったあとに、弱音をもらしたか。1日に1試合までにするために残す（PRC-writing）
    timid: bool
    # 文の根拠に挙げた因縁。出典を画面に出す
    stories: tuple[Told, ...] = ()


@dataclass(frozen=True, slots=True)
class WrittenPrediction:
    """AI が決めた予想と、その文。文が確かめを通らない試合は、予想も出さない（PRC-trouble）。"""

    pick: Pick
    # 計算と違う予想にしたわけ、スコアを振ったわけ。どちらでもなければ空
    why: Line | None
    writing: PredictionWriting


@dataclass(frozen=True, slots=True)
class CheckPoint:
    """読みの1つが、当たったか。"""

    hit: bool
    label: str
    sources: frozenset[Source]


@dataclass(frozen=True, slots=True)
class ResultWriting:
    """試合後の文。"""

    headline: Line
    points: tuple[CheckPoint, ...]
    body: Line
    fan_home: Line
    fan_visitor: Line
    # 1球ごとの記録で足す「おまけの一言」。材料がなければ空
    extra: Line | None = None


def sources_of(facts: Sequence[Fact], cited: Sequence[str]) -> frozenset[Source]:
    """文の根拠にした材料の、取得元。

    根拠を1つも挙げていない文には、渡した材料の全部の取得元を付ける。付け忘れると、止めても消えないため。
    """
    used = [fact for fact in facts if fact.fact_id in cited] or facts
    return frozenset(source for fact in used for source in fact.sources)
