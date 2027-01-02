# 仕様: PRC-morning, PRC-results, PRC-standings, PRC-writing, PRC-pick, SCR-game
# 設計: ARC-guards, ARC-notes
"""予想、答え合わせ、順位表の一言を書かせ、確かめの済んだものだけを返す。"""

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from yakiu.domain.estimate import Material
from yakiu.domain.game import Side
from yakiu.domain.materials import STORY_LABEL
from yakiu.domain.odds import Chance
from yakiu.domain.pick import Basis, Pick, differs, is_reversed, pick_problems, swings_of
from yakiu.domain.scoring import Mark, Score
from yakiu.domain.source import Source
from yakiu.domain.writing import (
    CheckPoint,
    Fact,
    Line,
    PredictionWriting,
    Reason,
    ResultWriting,
    Section,
    Told,
    WrittenPrediction,
    sources_of,
)
from yakiu.writer.ask import Pen
from yakiu.writer.check import Checked, Passages, Task, write
from yakiu.writer.numbers import amounts
from yakiu.writer.prompts import (
    COMMENT_ROLE,
    EXTRA_ROLE,
    PREDICTION_ROLE,
    RESULT_ROLE,
    listed,
    request_text,
)
from yakiu.writer.style import (
    COMMENT_LIMIT,
    EXTRA_LIMIT,
    FAN_LIMIT,
    PREDICTION_LIMIT,
    RESULT_LIMIT,
    Miss,
    Passage,
    Problem,
    length,
)

# 理屈から予想までの長さに数える場所
_COUNTED = ("sections", "closing")
_DECIDED = "決まった"
_DECIDED_WORDS = re.compile("決ま|決定|確定")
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
    timid: bool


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
class ExtraDraft:
    extra: Cited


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
    """予想を書かせるのに渡すもの。調べた因縁の中の数のほかは、数字は全部、プログラムが出したもの。

    得点の見込みと出やすいスコアは、文の根拠にも使うので、facts に入れる。
    """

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
    # 同じ日の、ほかの試合の答え合わせの文。同じ言い回しを続けないために見せる
    told: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ExtraBrief:
    """おまけの一言を書かせるのに渡すもの。facts は、1球ごとの記録から作ったものだけ。"""

    matchup: Matchup
    facts: tuple[Fact, ...]
    # すぐ上に出る言い訳。同じ話の繰り返しを避けるために見せる
    body: str


@dataclass(frozen=True, slots=True)
class CommentBrief:
    league: str
    facts: tuple[Fact, ...]
    # 直近7日ぶん
    recent: tuple[str, ...] = ()


def _score_text(matchup: Matchup, score: Score) -> str:
    """画面と同じく、ホームの得点を先に書く。"""
    runs = f"{matchup.home} {score.home}点、{matchup.visitor} {score.visitor}点"
    if score.winner is None:
        return f"{score.home}-{score.visitor} の引き分け（{runs}）"
    winner = matchup.sides[score.winner]
    return f"{score.home}-{score.visitor} で{winner}の勝ち（{runs}、{score.margin}点差）"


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
        ("計算と逆にするのに使える材料と、有利なほう", listed(edges) or "なし"),
        ("今日の様子", brief.today.notes),
        ("もう使った理屈", listed(brief.today.theories)),
        ("もう使った書き出し", listed(brief.today.openings)),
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
            problems=lambda draft, found: tuple(_prediction_problems(draft, found, brief)),
        ),
    )
    return _prediction(checked, brief)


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


def _prediction_problems(
    draft: PredictionDraft, found: Passages, brief: PredictionBrief
) -> Iterator[Problem]:
    if min(draft.home_runs, draft.visitor_runs) < 0:
        yield Problem(Miss.PICK, "得点が0より小さい")
        return
    for text in pick_problems(_pick(draft, draft.reason.text), brief.chance, brief.edges):
        yield Problem(Miss.PICK, text)
    total = sum(length(x.text) for x in found.values() if x.place.startswith(_COUNTED))
    if total > PREDICTION_LIMIT:
        text = f"sections と closing が、合わせて{total}字ある。{PREDICTION_LIMIT}字までにする"
        yield Problem(Miss.LENGTH, text)
    if not draft.theory.strip():
        yield Problem(Miss.EMPTY, "theory が空")
    if draft.theory.strip() in brief.today.theories:
        yield Problem(Miss.REPEATED, f"theory の「{draft.theory}」は、もう使った")
    if not draft.reasons or not draft.sections:
        yield Problem(Miss.EMPTY, "reasons か sections が空")
    yield from _evidence_problems(draft, brief)


def _evidence_problems(draft: PredictionDraft, brief: PredictionBrief) -> Iterator[Problem]:
    """理由の有利なほうと図が、根拠に挙げた材料と合わない所。"""
    facts = {x.fact_id: x for x in brief.facts}
    for i, reason in enumerate(draft.reasons):
        sides = {facts[x].favors for x in reason.facts if x in facts}
        if not reason.facts:
            yield Problem(Miss.EVIDENCE, f"reasons{i}: 根拠の材料がない")
        elif sides and _side(reason.favors) not in sides:
            yield Problem(Miss.EVIDENCE, f"reasons{i}: 有利なほうが、根拠の材料と合わない")
        # 理由は「試合前の読み」として答え合わせに渡る。調べた話だと分からなくなるので、使わせない
        if any(facts[x].links for x in reason.facts if x in facts):
            yield Problem(Miss.EVIDENCE, f"reasons{i}: 因縁は、理由のまとめの根拠に使えない")
    for i, section in enumerate(draft.sections):
        if section.figure and (section.figure not in facts or not facts[section.figure].figure):
            yield Problem(Miss.EVIDENCE, f"sections{i}: 材料「{section.figure}」に図はない")


def _side(favors: str) -> Side | None:
    return None if favors == "even" else Side(favors)


def _pick(draft: PredictionDraft, reason: str) -> Pick:
    return Pick(_score_of(draft), reason.strip(), frozenset(draft.used), frozenset(draft.basis))


def _clean_pick(draft: PredictionDraft, reason: str, chance: Chance) -> Pick:
    """要らないわけや材料を外す。残すと、計算どおりの試合に、逆にしたわけや振ったわけが出る。"""
    pick = _pick(draft, reason)
    swung = bool(swings_of(pick.score))
    return Pick(
        pick.score,
        pick.reason if swung or differs(pick.score, chance) else "",
        pick.used if is_reversed(pick.score, chance) else frozenset(),
        pick.basis if swung else frozenset(),
    )


def _line(passage: Passage, facts: Sequence[Fact]) -> Line:
    return Line(passage.text, sources_of(facts, passage.cited))


def _told(facts: Sequence[Fact], shown: Sequence[Passage]) -> tuple[Told, ...]:
    """画面に出る文が話した因縁。根拠の挙げ忘れも数える。"""
    used = {x for passage in shown for x in (*passage.cited, *passage.missed)}
    return tuple(
        Told(x.text.removeprefix(STORY_LABEL), x.links)
        for x in facts
        if x.links and x.fact_id in used
    )


def _prediction(checked: Checked[PredictionDraft], brief: PredictionBrief) -> WrittenPrediction:
    draft, found, facts = checked.draft, checked.passages, brief.facts
    figures = {x.fact_id: x for x in facts if x.figure}
    reason = found.get("reason")
    pick = _clean_pick(draft, reason.text if reason else "", brief.chance)

    def line(place: str) -> Line:
        return _line(found[place], facts)

    def pair(first: str, second: str) -> tuple[Line, Line, frozenset[Source]]:
        one, other = line(first), line(second)
        return one, other, one.sources | other.sources

    def reason_of(index: int, favors: str) -> Reason:
        title, note, sources = pair(f"reasons{index}.title", f"reasons{index}.note")
        return Reason(_side(favors), title.text, note.text, sources)

    def section_of(index: int, figure: Fact | None) -> Section:
        title, body, sources = pair(f"sections{index}.title", f"sections{index}.body")
        # 図の数字の取得元を止めたときも、この段落を消す
        shown = figure.sources if figure else frozenset()
        return Section(title.text, body.text, figure.figure if figure else None, sources | shown)

    why = _line(reason, facts) if reason and pick.reason else None
    shown = [x for x in found.values() if x is not reason or why]
    return WrittenPrediction(
        pick=pick,
        why=why,
        writing=PredictionWriting(
            theory=draft.theory.strip(),
            teaser=line("teaser"),
            say=line("say"),
            reasons=tuple(reason_of(i, x.favors) for i, x in enumerate(draft.reasons)),
            sections=tuple(
                section_of(i, figures.get(x.figure)) for i, x in enumerate(draft.sections)
            ),
            closing=line("closing"),
            risk=line("risk"),
            fan_home=line("fan_home"),
            fan_visitor=line("fan_visitor"),
            timid=draft.timid,
            stories=_told(facts, shown),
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
        ("もう使った書き出し", listed(brief.openings)),
        ("今日もう書いた答え合わせ", listed(brief.told)),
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
            problems=lambda draft, _: () if draft.points else (Problem(Miss.EMPTY, "points が空"),),
        ),
    )
    found = checked.passages

    def line(place: str) -> Line:
        return _line(found[place], brief.facts)

    def point_of(index: int, point: PointDraft) -> CheckPoint:
        label = line(_point_place(index, point))
        return CheckPoint(point.hit, label.text, label.sources)

    return ResultWriting(
        headline=line("headline"),
        points=tuple(point_of(i, x) for i, x in enumerate(checked.draft.points)),
        body=line("body"),
        fan_home=line("fan_home"),
        fan_visitor=line("fan_visitor"),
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


def extra(pen: Pen, brief: ExtraBrief) -> Line:
    """答え合わせの下に付ける、おまけの一言を書かせる。

    答え合わせとは別に頼む。1球ごとの記録がほかの文に混ざると、止めても消せず、
    この一言が確かめを通らないと、答え合わせまで外れるため。
    """
    checked = write(
        pen,
        Task(
            purpose="おまけの一言",
            role=EXTRA_ROLE,
            text=request_text(
                [("試合", brief.matchup.text), ("すぐ上に出る言い訳", brief.body)], brief.facts
            ),
            shape=ExtraDraft,
            facts=brief.facts,
            known=lambda _: (brief.matchup.text,),
            passages=lambda draft: (_passage("extra", draft.extra, limit=EXTRA_LIMIT),),
            problems=lambda _, __: (),
        ),
    )
    return _line(checked.passages["extra"], brief.facts)


def comment(pen: Pen, brief: CommentBrief) -> Line:
    """リーグの順位表に付ける一言を書かせる。"""
    checked = write(
        pen,
        Task(
            purpose="順位表の一言",
            role=COMMENT_ROLE,
            text=request_text(
                [("リーグ", brief.league), ("直近の一言", listed(brief.recent))], brief.facts
            ),
            shape=CommentDraft,
            facts=brief.facts,
            known=lambda _: (brief.league,),
            passages=lambda draft: (_passage("comment", draft.comment, limit=COMMENT_LIMIT),),
            problems=lambda _, found: tuple(_comment_problems(found["comment"], brief)),
        ),
    )
    return _line(checked.passages["comment"], brief.facts)


def _comment_problems(passage: Passage, brief: CommentBrief) -> Iterator[Problem]:
    if not amounts(passage.text):
        yield Problem(Miss.EVIDENCE, "comment: 根拠になる数字がない")
    decided = any(_DECIDED in x.text for x in brief.facts if x.fact_id in passage.cited)
    if _DECIDED_WORDS.search(passage.text) and not decided:
        text = f"comment: 根拠の材料に「{_DECIDED}」とないのに、決まったと書いている"
        yield Problem(Miss.DECIDED, text)
