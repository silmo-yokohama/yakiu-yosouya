# 仕様: PRC-morning, PRC-results, PRC-writing
# 設計: ARC-guards, ARC-notes
"""書かせた文を、プログラムと別の AI で確かめ、合うまで書き直させる。"""

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, replace

from yakiu.domain.spend import Level
from yakiu.domain.writing import Fact
from yakiu.writer.ask import NoWritingError, Pen, Question, ask
from yakiu.writer.numbers import unknown_numbers
from yakiu.writer.prompts import CHECKER_ROLE, checker_text, retry_text
from yakiu.writer.style import Miss, Passage, Problem, style_problems, tidy

# 最初の1回を入れた、書く回数（PRC-morning）。口調や長さだけの書き直しで額がふくらむのを防ぐ。
# 1試合の額は、費用の検証で測って見直す
TRIES = 3
# 50ドルに早く届いたときと、80ドルを超えたときは、書き直しを1回までにする（PRC-budget）
CAREFUL_TRIES = 2
# 数字の合わない回に数える種類（ARC-guards）。ほかは、口調や長さと同じ回数まで書き直せる
_WRONG = frozenset({Miss.NUMBER, Miss.UNKNOWN_FACT, Miss.MISMATCH})
# 続けてこの回数、数字が合わなければ、文を外す
MISMATCHES = 2


class DroppedWritingError(NoWritingError):
    """書き直しても、確かめを通らなかった。"""


@dataclass(frozen=True, slots=True)
class Finding:
    """確かめ役が見つけた、材料と食い違う所。"""

    place: str
    why: str


@dataclass(frozen=True, slots=True)
class Fix:
    """口調の直し。before は、文の中にそのままある言葉。"""

    place: str
    before: str
    after: str


@dataclass(frozen=True, slots=True)
class Uncited:
    """文が使っているのに、根拠に挙げていない材料。"""

    place: str
    facts: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Report:
    """確かめ役の返事。"""

    mismatches: tuple[Finding, ...]
    uncited: tuple[Uncited, ...]
    fixes: tuple[Fix, ...]


# 場所の名前から、確かめる文を引く表
type Passages = Mapping[str, Passage]


@dataclass(frozen=True, slots=True)
class Task[Draft]:
    """書かせる文の1まとまり。"""

    purpose: str
    role: str
    text: str
    shape: type[Draft]
    facts: tuple[Fact, ...]
    # どの文にも書いてよい、試合の名前や決めたスコア
    known: Callable[[Draft], Sequence[str]]
    passages: Callable[[Draft], Sequence[Passage]]
    # 数字と口調のほかの、決まりに合わない所。直しを当てたあとの文で見る
    problems: Callable[[Draft, Passages], Sequence[Problem]]


@dataclass(frozen=True, slots=True)
class Checked[Draft]:
    """確かめの済んだ文。passages の根拠には、確かめ役が見つけた挙げ忘れも入る。"""

    draft: Draft
    passages: Passages


def write[Draft](pen: Pen, task: Task[Draft]) -> Checked[Draft]:
    """書かせて、確かめる。数字が2回続けて合わないか、書く回数を使い切ったら、例外にする。"""
    text = task.text
    missed = 0
    tried = 0
    while True:
        tried += 1
        draft = ask(pen, Question(task.purpose, task.role, text, task.shape, "medium"))
        passages = tuple(replace(x, text=tidy(x.text)) for x in task.passages(draft))
        problems = _by_program(task, draft, passages)
        if not problems:
            passages, problems = _by_checker(pen, task, draft, passages)
        if not problems:
            return Checked(draft, _by_place(passages))
        kinds = frozenset(x.miss for x in problems)
        pen.misses.append((task.purpose, kinds))
        wrong = bool(kinds & _WRONG)
        missed = missed + 1 if wrong else 0
        most = TRIES if pen.level() is Level.NORMAL else CAREFUL_TRIES
        if missed >= MISMATCHES or tried >= most:
            kind = "数字が材料と合わない" if wrong else "決まりに合わない"
            message = f"{task.purpose}の文を外した。{tried}回書いて、{kind}"
            raise DroppedWritingError(message)
        text = retry_text(task.text, passages, [x.text for x in problems])


def number_problems(
    passages: Sequence[Passage], facts: Sequence[Fact], known: Sequence[str]
) -> tuple[Problem, ...]:
    """文ごとに、根拠に挙げた材料だけと突き合わせる。ほかの材料の数字と偶然合っても通さない。"""
    texts = {fact.fact_id: fact.text for fact in facts}
    found: list[Problem] = []
    for one in passages:
        found += [
            Problem(Miss.UNKNOWN_FACT, f"{one.place}: 材料「{x}」はない")
            for x in one.cited
            if x not in texts
        ]
        have = [*known, *(texts[x] for x in one.cited if x in texts)]
        found += [
            Problem(Miss.NUMBER, f"{one.place}: 「{number}」が、根拠に挙げた材料にない")
            for number in unknown_numbers(one.text, have, guess=one.guess)
        ]
    return tuple(found)


def _by_place(passages: Sequence[Passage]) -> Passages:
    return {x.place: x for x in passages}


def _by_program[Draft](
    task: Task[Draft], draft: Draft, passages: Sequence[Passage]
) -> tuple[Problem, ...]:
    return (
        *number_problems(passages, task.facts, task.known(draft)),
        *style_problems(passages),
        *task.problems(draft, _by_place(passages)),
    )


def _by_checker[Draft](
    pen: Pen, task: Task[Draft], draft: Draft, passages: tuple[Passage, ...]
) -> tuple[tuple[Passage, ...], tuple[Problem, ...]]:
    text = checker_text(passages, task.facts, task.known(draft))
    purpose = f"{task.purpose}の確かめ"
    report = ask(pen, Question(purpose, CHECKER_ROLE, text, Report, "low"))
    if report.mismatches:
        return passages, _mismatches(report)
    fact_ids = {x.fact_id for x in task.facts}
    fixed, left = apply_fixes(add_cites(passages, report.uncited, fact_ids), report.fixes)
    # 直したせいで数字や長さが崩れていないかを、もう一度見る
    problems = (*_by_program(task, draft, fixed), *left)
    if not report.fixes or problems:
        return fixed, problems
    # 直した言葉に、材料にない話が混ざっていないかも見る。口調の直しは、もう当てない。切りがないため
    text = checker_text(fixed, task.facts, task.known(draft))
    again = ask(pen, Question(purpose, CHECKER_ROLE, text, Report, "low"))
    return add_cites(fixed, again.uncited, fact_ids), _mismatches(again)


def _mismatches(report: Report) -> tuple[Problem, ...]:
    return tuple(Problem(Miss.MISMATCH, f"{x.place}: {x.why}") for x in report.mismatches)


def add_cites(
    passages: Sequence[Passage], uncited: Sequence[Uncited], fact_ids: Collection[str]
) -> tuple[Passage, ...]:
    """根拠の挙げ忘れを足す。足りないと、取得元を止めても文が残るため。

    1つも挙げていない文は、全部の取得元が付くので、根拠には足さず、分けて持つ。
    確かめ役がない番号を返すことがあるので、ある番号だけを足す。
    """
    found: list[Passage] = []
    for passage in passages:
        more = tuple(
            y for x in uncited if x.place == passage.place for y in x.facts if y in fact_ids
        )
        if passage.cited:
            found.append(replace(passage, cited=(*passage.cited, *more)))
        else:
            found.append(replace(passage, missed=(*passage.missed, *more)))
    return tuple(found)


def apply_fixes(
    passages: Sequence[Passage], fixes: Sequence[Fix]
) -> tuple[tuple[Passage, ...], tuple[Problem, ...]]:
    """直した文と、場所が1つに決まらず直せなかった所。"""
    texts = {x.place: x.text for x in passages}
    left: list[Problem] = []
    for fix in fixes:
        if fix.before and texts.get(fix.place, "").count(fix.before) == 1:
            texts[fix.place] = tidy(texts[fix.place].replace(fix.before, fix.after))
        else:
            text = f"{fix.place}: 「{fix.before}」を「{fix.after}」の向きで直す"
            left.append(Problem(Miss.UNFIXED, text))
    return tuple(replace(x, text=texts[x.place]) for x in passages), tuple(left)
