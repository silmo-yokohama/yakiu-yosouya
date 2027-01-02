# 仕様: PRC-morning, PRC-results, PRC-standings, PRC-writing, PRC-pick
# 設計: ARC-guards
"""予想、答え合わせ、順位表の一言を書かせ、確かめの済んだものだけを返す。"""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from yakiu.domain.estimate import Material
from yakiu.domain.game import Side
from yakiu.domain.odds import Chance
from yakiu.domain.pick import Basis, Pick, pick_problems
from yakiu.domain.scoring import Mark, Score
from yakiu.domain.writing import (
    CheckPoint,
    Fact,
    Line,
    PredictionWriting,
    Reason,
    ResultWriting,
    Section,
    WrittenPrediction,
    sources_of,
)
from yakiu.writer.ask import Pen
from yakiu.writer.check import Checked, Task, write
from yakiu.writer.numbers import amounts
from yakiu.writer.prompts import COMMENT_ROLE, PREDICTION_ROLE, RESULT_ROLE, request_text
from yakiu.writer.style import FAN_LIMIT, Passage, length

PREDICTION_LIMIT = 800
RESULT_LIMIT = 500
COMMENT_LIMIT = 80
_DECIDED = "決まった"
# 画面に出す採点の言葉（SCR-common）
_MARKS = {
    Mark.EXACT: "勝敗もスコアも当たり",
    Mark.HIT: "勝敗は当たり、スコアは外れ",
    Mark.MISS: "勝敗もスコアも外れ",
}


@dataclass(frozen=True, slots=True)
class Cited:
    """AI が書いた文と、根拠にした材料の番号。"""

    text: str
    facts: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ReasonDraft:
    favors: Literal["home", "visitor", "even"]
    title: str
    note: str
    facts: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SectionDraft:
    title: str
    body: str
    facts: tuple[str, ...]
    figure: str


@dataclass(frozen=True, slots=True)
class PredictionDraft:
    """AI に返させる予想の形。並びは、決めてから書くように、予想を先にする。"""

    home_runs: int
    visitor_runs: int
    used: tuple[Material, ...]
    basis: tuple[Basis, ...]
    reason: Cited
    theory: str
    teaser: Cited
    say: Cited
    reasons: tuple[ReasonDraft, ...]
    sections: tuple[SectionDraft, ...]
    closing: Cited
    risk: Cited
    fan_home: Cited
    fan_visitor: Cited


@dataclass(frozen=True, slots=True)
class PointDraft:
    label: str
    hit: bool
    facts: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ResultDraft:
    headline: Cited
    points: tuple[PointDraft, ...]
    body: Cited
    fan_home: Cited
    fan_visitor: Cited


@dataclass(frozen=True, slots=True)
class CommentDraft:
    comment: Cited


@dataclass(frozen=True, slots=True)
class Matchup:
    """どの試合か。day は「4月3日」の形。"""

    day: str
    home: str
    visitor: str
    park: str

    @property
    def text(self) -> str:
        return f"{self.day}、{self.park}。ホーム {self.home}、ビジター {self.visitor}"

    @property
    def sides(self) -> Mapping[str, str]:
        return {Side.HOME: self.home, Side.VISITOR: self.visitor}


@dataclass(frozen=True, slots=True)
class Today:
    """同じ日と、直近の試合で書いたこと。続けて同じにしないために渡す。"""

    # その日の試合の数での目安や、もう振った試合、過去の予想の傾向
    notes: str = ""
    theories: tuple[str, ...] = ()
    openings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PredictionBrief:
    """予想を書かせるのに渡すもの。数字は全部、プログラムが出したもの。"""

    matchup: Matchup
    chance: Chance
    facts: tuple[Fact, ...]
    edges: Mapping[Material, Side]
    today: Today = field(default_factory=Today)


@dataclass(frozen=True, slots=True)
class ResultBrief:
    """答え合わせを書かせるのに渡すもの。facts には、試合前の読みも入れる。"""

    matchup: Matchup
    predicted: Score
    actual: Score
    mark: Mark
    facts: tuple[Fact, ...]
    openings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CommentBrief:
    league: str
    facts: tuple[Fact, ...]
    # 直近7日ぶん
    recent: tuple[str, ...] = ()


def _listed(items: Sequence[str]) -> str:
    return "\n".join(f"- {x}" for x in items)


def _score_text(matchup: Matchup, score: Score) -> str:
    """画面と同じく、ホームの得点を先に書く。"""
    if score.winner is None:
        return f"{score.home}-{score.visitor} の引き分け"
    return (
        f"{score.home}-{score.visitor} で{matchup.sides[score.winner]}の勝ち（{score.margin}点差）"
    )


def _chance_text(matchup: Matchup, chance: Chance) -> str:
    return (
        f"勝つ確率 {matchup.home} {chance.home}%、{matchup.visitor} {chance.visitor}%、"
        f"引き分け {chance.draw}%。差は{chance.gap}ポイント"
    )


def _passage(
    place: str, cited: Cited, *, limit: int | None = None, guess: bool = False, marks: bool = False
) -> Passage:
    return Passage(place, cited.text, cited.facts, limit=limit, guess=guess, marks=marks)


def predict(pen: Pen, brief: PredictionBrief) -> WrittenPrediction:
    """1試合の勝敗とスコアを決めさせ、文を書かせる。"""
    edges = [f"{x.value}: {brief.matchup.sides[side]}" for x, side in brief.edges.items()]
    parts = [
        ("試合", brief.matchup.text),
        ("計算の結果", _chance_text(brief.matchup, brief.chance)),
        ("計算と逆にするのに使える材料と、有利なほう", _listed(edges) or "なし"),
        ("今日の様子", brief.today.notes),
        ("もう使った理屈", _listed(brief.today.theories)),
        ("もう使った書き出し", _listed(brief.today.openings)),
    ]
    checked = write(
        pen,
        Task(
            purpose="予想",
            role=PREDICTION_ROLE,
            text=request_text(parts, brief.facts),
            shape=PredictionDraft,
            facts=brief.facts,
            known=lambda draft: (
                brief.matchup.text,
                _chance_text(brief.matchup, brief.chance),
                f"予想 {_score_text(brief.matchup, _score_of(draft))}",
            ),
            passages=_prediction_passages,
            problems=lambda draft: tuple(_prediction_problems(draft, brief)),
        ),
    )
    return _prediction(checked, brief.facts)


def _score_of(draft: PredictionDraft) -> Score:
    return Score(home=draft.home_runs, visitor=draft.visitor_runs)


def _prediction_passages(draft: PredictionDraft) -> tuple[Passage, ...]:
    return (
        *([_passage("reason", draft.reason)] if draft.reason.text.strip() else []),
        _passage("teaser", draft.teaser),
        _passage("say", draft.say),
        *(
            Passage(f"reasons{i}.{name}", text, x.facts)
            for i, x in enumerate(draft.reasons)
            for name, text in (("title", x.title), ("note", x.note))
        ),
        *(
            Passage(f"sections{i}.{name}", text, x.facts, marks=name == "body")
            for i, x in enumerate(draft.sections)
            for name, text in (("title", x.title), ("body", x.body))
        ),
        _passage("closing", draft.closing, guess=True, marks=True),
        _passage("risk", draft.risk, guess=True),
        _passage("fan_home", draft.fan_home, limit=FAN_LIMIT, guess=True),
        _passage("fan_visitor", draft.fan_visitor, limit=FAN_LIMIT, guess=True),
    )


def _prediction_problems(draft: PredictionDraft, brief: PredictionBrief) -> Iterator[str]:
    if min(draft.home_runs, draft.visitor_runs) < 0:
        yield "得点が0より小さい"
        return
    yield from pick_problems(_pick(draft, draft.reason.text), brief.chance, brief.edges)
    total = length(draft.closing.text) + sum(length(x.title + x.body) for x in draft.sections)
    if total > PREDICTION_LIMIT:
        yield f"sections と closing が、合わせて{total}字ある。{PREDICTION_LIMIT}字までにする"
    if not draft.theory.strip():
        yield "theory が空"
    if draft.theory.strip() in brief.today.theories:
        yield f"theory の「{draft.theory}」は、もう使った"
    if not draft.reasons or not draft.sections:
        yield "reasons か sections が空"
    yield from _evidence_problems(draft, brief)


def _evidence_problems(draft: PredictionDraft, brief: PredictionBrief) -> Iterator[str]:
    """理由の有利なほうと図が、根拠に挙げた材料と合わない所。"""
    facts = {x.fact_id: x for x in brief.facts}
    for i, reason in enumerate(draft.reasons):
        sides = {facts[x].favors for x in reason.facts if x in facts}
        if not reason.facts:
            yield f"reasons{i}: 根拠の材料がない"
        elif sides and _side(reason.favors) not in sides:
            yield f"reasons{i}: 有利なほうが、根拠の材料と合わない"
    for i, section in enumerate(draft.sections):
        if section.figure and (section.figure not in facts or not facts[section.figure].figure):
            yield f"sections{i}: 材料「{section.figure}」に図はない"


def _side(favors: str) -> Side | None:
    return None if favors == "even" else Side(favors)


def _pick(draft: PredictionDraft, reason: str) -> Pick:
    return Pick(_score_of(draft), reason.strip(), frozenset(draft.used), frozenset(draft.basis))


def _prediction(checked: Checked[PredictionDraft], facts: tuple[Fact, ...]) -> WrittenPrediction:
    draft, texts = checked.draft, checked.texts
    figures = {x.fact_id: x.figure for x in facts}

    def line(place: str, cited: Cited) -> Line:
        return Line(texts[place], sources_of(facts, cited.facts))

    why = line("reason", draft.reason) if "reason" in texts else None
    return WrittenPrediction(
        pick=_pick(draft, why.text if why else ""),
        why=why,
        writing=PredictionWriting(
            theory=draft.theory.strip(),
            teaser=line("teaser", draft.teaser),
            say=line("say", draft.say),
            reasons=tuple(
                Reason(
                    favors=_side(x.favors),
                    title=texts[f"reasons{i}.title"],
                    note=texts[f"reasons{i}.note"],
                    sources=sources_of(facts, x.facts),
                )
                for i, x in enumerate(draft.reasons)
            ),
            sections=tuple(
                Section(
                    title=texts[f"sections{i}.title"],
                    body=texts[f"sections{i}.body"],
                    figure=figures.get(x.figure),
                    # 図の数字の取得元を止めたときも、この段落を消す
                    sources=sources_of(facts, x.facts)
                    | (sources_of(facts, (x.figure,)) if x.figure else frozenset()),
                )
                for i, x in enumerate(draft.sections)
            ),
            closing=line("closing", draft.closing),
            risk=line("risk", draft.risk),
            fan_home=line("fan_home", draft.fan_home),
            fan_visitor=line("fan_visitor", draft.fan_visitor),
        ),
    )


def review(pen: Pen, brief: ResultBrief) -> ResultWriting:
    """終わった1試合の、答え合わせの文を書かせる。"""
    known = (
        brief.matchup.text,
        f"予想 {_score_text(brief.matchup, brief.predicted)}",
        f"結果 {_score_text(brief.matchup, brief.actual)}",
    )
    parts = [
        ("試合", "\n".join(known)),
        ("採点", _MARKS[brief.mark]),
        ("もう使った書き出し", _listed(brief.openings)),
    ]
    checked = write(
        pen,
        Task(
            purpose="答え合わせ",
            role=RESULT_ROLE,
            text=request_text(parts, brief.facts),
            shape=ResultDraft,
            facts=brief.facts,
            known=lambda _: known,
            passages=_result_passages,
            problems=lambda draft: () if draft.points else ("points が空",),
        ),
    )
    draft, texts = checked.draft, checked.texts

    def line(place: str, cited: Cited) -> Line:
        return Line(texts[place], sources_of(brief.facts, cited.facts))

    return ResultWriting(
        headline=line("headline", draft.headline),
        points=tuple(
            CheckPoint(x.hit, texts[_point_place(i, x)], sources_of(brief.facts, x.facts))
            for i, x in enumerate(draft.points)
        ),
        body=line("body", draft.body),
        fan_home=line("fan_home", draft.fan_home),
        fan_visitor=line("fan_visitor", draft.fan_visitor),
    )


def _point_place(index: int, point: PointDraft) -> str:
    """確かめ役にも印が見えるように、場所の名前に入れる。"""
    return f"points{index}{'○' if point.hit else '×'}"


def _result_passages(draft: ResultDraft) -> tuple[Passage, ...]:
    return (
        _passage("headline", draft.headline),
        *(Passage(_point_place(i, x), x.label, x.facts) for i, x in enumerate(draft.points)),
        _passage("body", draft.body, limit=RESULT_LIMIT, marks=True),
        _passage("fan_home", draft.fan_home, limit=FAN_LIMIT),
        _passage("fan_visitor", draft.fan_visitor, limit=FAN_LIMIT),
    )


def comment(pen: Pen, brief: CommentBrief) -> Line:
    """リーグの順位表に付ける一言を書かせる。"""
    checked = write(
        pen,
        Task(
            purpose="順位表の一言",
            role=COMMENT_ROLE,
            text=request_text(
                [("リーグ", brief.league), ("直近の一言", _listed(brief.recent))], brief.facts
            ),
            shape=CommentDraft,
            facts=brief.facts,
            known=lambda _: (brief.league,),
            passages=lambda draft: (_passage("comment", draft.comment, limit=COMMENT_LIMIT),),
            problems=lambda draft: tuple(_comment_problems(draft, brief)),
        ),
    )
    cited = checked.draft.comment.facts
    return Line(checked.texts["comment"], sources_of(brief.facts, cited))


def _comment_problems(draft: CommentDraft, brief: CommentBrief) -> Iterator[str]:
    text = draft.comment.text
    if not amounts(text):
        yield "comment: 根拠になる数字がない"
    if _DECIDED in text and not any(_DECIDED in x.text for x in brief.facts):
        yield f"comment: まだ決まっていないのに「{_DECIDED}」と書いている"
