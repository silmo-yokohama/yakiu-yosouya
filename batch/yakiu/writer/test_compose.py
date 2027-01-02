# 仕様: PRC-morning, PRC-results, PRC-standings, PRC-writing, PRC-pick, SCR-game
# 設計: ARC-guards, ARC-notes
"""架空の試合と、決めた順に返す架空の Claude API で、確かめて書き直すまでの流れを見る。"""

from copy import deepcopy
from dataclasses import replace

import pytest

from tests.samples import HOME, VISITOR, ScriptedClaude
from yakiu.domain.estimate import Material
from yakiu.domain.game import Side
from yakiu.domain.notes import Link
from yakiu.domain.odds import Chance
from yakiu.domain.scoring import Mark, Score
from yakiu.domain.source import Source
from yakiu.domain.spend import Level
from yakiu.domain.writing import Fact, Line, Stat, Told, WrittenPrediction
from yakiu.writer.ask import Pen, UnusableReplyError
from yakiu.writer.check import DroppedWritingError
from yakiu.writer.compose import (
    CommentBrief,
    ExtraBrief,
    Matchup,
    PredictionBrief,
    ResultBrief,
    Today,
    comment,
    extra,
    predict,
    review,
)
from yakiu.writer.style import Miss
from yakiu.writer.test_ask import Book

NPB = frozenset({Source.NPB})
FIGURE = Stat("直近3試合の防御率", "1.50")
FACTS = (
    Fact("f1", f"{HOME}の先発は直近3試合の防御率1.50", NPB, Side.HOME, FIGURE),
    Fact("f2", f"{VISITOR}は直近10試合で7勝3敗", NPB, Side.VISITOR),
    Fact("f3", f"{VISITOR}の守りの指標は4位", frozenset({Source.BASEMENT})),
)
MATCHUP = Matchup("5月3日", HOME, VISITOR, "港町球場")
BRIEF = PredictionBrief(
    MATCHUP,
    Chance(54, 42, 4),
    FACTS,
    {Material.FORM: Side.VISITOR},
    Today(theories=("先発の勢い理論",), openings=("きょうは荒れる",)),
)
CLEAN: dict[str, object] = {"mismatches": [], "uncited": [], "fixes": []}


def _cited(text: str, *facts: str) -> dict[str, object]:
    return {"text": text, "facts": list(facts)}


def _draft(**changed: object) -> dict[str, object]:
    draft: dict[str, object] = {
        "home_runs": 3,
        "visitor_runs": 2,
        "used": [],
        "basis": [],
        "reason": _cited(""),
        "theory": "港風理論",
        "teaser": _cited("先発が抑えて逃げ切るやろ。", "f1"),
        "say": _cited("3-2で港町や\nたぶんな"),
        "reasons": [
            {"favors": "home", "title": "先発がええ", "note": "防御率1.50って何", "facts": ["f1"]}
        ],
        "sections": [
            {"title": "先発", "body": "*防御率1.50* やぞ", "facts": ["f1"], "figure": "f1"}
        ],
        "closing": _cited("3-2で港町の勝ち"),
        "risk": _cited("7回に2点取られたら終わり"),
        "fan_home": _cited("3-2とか胃が痛いわ"),
        "fan_visitor": _cited("7勝3敗やぞ、なめんな", "f2"),
        "timid": False,
    }
    return {**deepcopy(draft), **changed}


def _predict(
    *replies: object, level: Level = Level.NORMAL
) -> tuple[WrittenPrediction, ScriptedClaude]:
    claude = ScriptedClaude(*replies)
    return predict(Pen(claude.client, Book(level)), BRIEF), claude


def _sent(claude: ScriptedClaude, index: int) -> str:
    return str(claude.calls[index]["messages"])


# 予想のスコアを変えても、数字は食い違わない文
NO_SCORE = {x: _cited("勝つわ") for x in ("say", "closing", "fan_home")}
REASONLESS = {"favors": "home", "title": "x", "note": "x", "facts": []}
WRONG = _draft(teaser=_cited("防御率1.05やぞ", "f1"))


def test_確かめの済んだ予想と文を返す() -> None:
    written, claude = _predict(_draft(), CLEAN)
    assert written.pick.score == Score(home=3, visitor=2)
    assert written.why is None
    writing = written.writing
    assert writing.teaser == Line("先発が抑えて逃げ切るやろ", NPB)
    assert writing.reasons[0].favors is Side.HOME
    assert writing.sections[0].figure == FIGURE
    # 根拠を挙げていない文は、どの取得元を止めても消える
    assert writing.closing.sources == {Source.NPB, Source.BASEMENT}
    assert len(claude.calls) == 2


def test_続けて使わない理屈と書き出しを渡す() -> None:
    _, claude = _predict(_draft(), CLEAN)
    assert "先発の勢い理論" in _sent(claude, 0)
    assert "きょうは荒れる" in _sent(claude, 0)


def test_役割の文は試合で変わらず控えを残す() -> None:
    _, claude = _predict(WRONG, _draft(), CLEAN)
    assert claude.calls[0]["system"] == claude.calls[1]["system"]
    assert "ephemeral" in str(claude.calls[0]["system"])


def test_数字が合わなければ直す所を伝えて書き直させる() -> None:
    written, claude = _predict(WRONG, _draft(), CLEAN)
    assert written.writing.teaser.text == "先発が抑えて逃げ切るやろ"
    assert "teaser: 「1.05」が、根拠に挙げた材料にない" in _sent(claude, 1)


def test_2回続けて数字が合わなければ文を外す() -> None:
    with pytest.raises(DroppedWritingError, match="2回書いて、数字"):
        _predict(WRONG, WRONG)


def test_ない材料を2回続けて根拠にしても文を外す() -> None:
    unknown = _draft(say=_cited("勝つわ", "f9"))
    with pytest.raises(DroppedWritingError, match="2回書いて、数字"):
        _predict(unknown, unknown)


def test_別のAIが見つけた食い違いも数字の合わない回に数える() -> None:
    found = {
        "mismatches": [{"place": "teaser", "why": "別の投手の数字"}],
        "uncited": [],
        "fixes": [],
    }
    with pytest.raises(DroppedWritingError, match="2回書いて、数字"):
        _predict(_draft(), found, WRONG)


def test_口調だけなら3回目まで書き直せる() -> None:
    rude = _draft(say=_cited("勝つンゴ"))
    written, _ = _predict(rude, rude, _draft(), CLEAN)
    assert written.writing.say.text == "3-2で港町や\nたぶんな"
    with pytest.raises(DroppedWritingError, match="3回書いて、決まり"):
        _predict(rude, rude, rude)


@pytest.mark.parametrize(
    ("wrong", "miss"),
    [
        ({"closing": _cited("あ" * 801)}, Miss.LENGTH),
        ({"theory": " "}, Miss.EMPTY),
        ({"say": _cited("勝つンゴ")}, Miss.WORD),
        ({"say": _cited("草\n草")}, Miss.ENDING),
        ({"say": _cited("*勝つわ*")}, Miss.MARK),
        ({"home_runs": 2, "visitor_runs": 3, **NO_SCORE}, Miss.PICK),
        ({"reasons": [REASONLESS]}, Miss.EVIDENCE),
        ({"theory": "先発の勢い理論"}, Miss.REPEATED),
    ],
)
def test_数字のほかの決まりは2回続けて合わなくても書き直せる(
    wrong: dict[str, object], miss: Miss
) -> None:
    pen = Pen(ScriptedClaude(_draft(**wrong), _draft(**wrong), _draft(), CLEAN).client, Book())
    predict(pen, BRIEF)
    assert pen.misses == [("予想", frozenset({miss}))] * 2


TOLD = replace(
    BRIEF,
    facts=(
        *FACTS,
        Fact(
            "f4",
            "因縁: 先発は2028年まで相手の選手",
            frozenset(),
            links=(Link("架空新聞", "https://example.com/a", "example.com"),),
        ),
    ),
)


def test_因縁の中の数は根拠に挙げた文でだけ書ける() -> None:
    told = _draft(say=_cited("2028年まで向こうにおったんやで", "f4"))
    written = predict(Pen(ScriptedClaude(told, CLEAN).client, Book()), TOLD)
    assert "2028年" in written.writing.say.text
    # 使った因縁だけ、出典を画面に出す
    assert written.writing.stories == (Told("先発は2028年まで相手の選手", TOLD.facts[-1].links),)
    bare = _draft(say=_cited("2028年まで向こうにおったんやで", "f1"))
    pen = Pen(ScriptedClaude(bare, _draft(), CLEAN).client, Book())
    assert predict(pen, TOLD).writing.stories == ()
    assert pen.misses == [("予想", frozenset({Miss.NUMBER}))]


@pytest.mark.parametrize("facts", [(), ("f1",)])
def test_根拠に挙げ忘れた因縁も出典を出す(facts: tuple[str, ...]) -> None:
    told = _draft(say=_cited("古巣相手やぞ、燃えるやろ", *facts))
    missed = {**CLEAN, "uncited": [{"place": "say", "facts": ["f4"]}]}
    writing = predict(Pen(ScriptedClaude(told, missed).client, Book()), TOLD).writing
    assert [x.text for x in writing.stories] == ["先発は2028年まで相手の選手"]


def test_画面に出さないわけだけが挙げた因縁は出さない() -> None:
    told = _draft(reason=_cited("古巣やからな", "f4"))
    written = predict(Pen(ScriptedClaude(told, CLEAN).client, Book()), TOLD)
    assert written.why is None
    assert written.writing.stories == ()


def test_因縁を理由のまとめの根拠にしたら書き直させる() -> None:
    reason = {"favors": "home", "title": "古巣", "note": "燃えるやろ", "facts": ["f1", "f4"]}
    pen = Pen(ScriptedClaude(_draft(reasons=[reason]), _draft(), CLEAN).client, Book())
    predict(pen, TOLD)
    assert pen.misses == [("予想", frozenset({Miss.EVIDENCE}))]


def test_当てられない口調の直しは数字の合わない回に数えない() -> None:
    left = {**CLEAN, "fixes": [{"place": "say", "before": "ない言葉", "after": "知らんけど"}]}
    pen = Pen(ScriptedClaude(_draft(), left, _draft(), left, _draft(), CLEAN).client, Book())
    predict(pen, BRIEF)
    assert pen.misses == [("予想", frozenset({Miss.UNFIXED}))] * 2


def test_数字とほかの決まりが混ざった回は数字の合わない回に数える() -> None:
    both = _draft(teaser=_cited("防御率1.05やぞ", "f1"), say=_cited("勝つンゴ"))
    pen = Pen(ScriptedClaude(both, both).client, Book())
    with pytest.raises(DroppedWritingError, match="2回書いて、数字"):
        predict(pen, BRIEF)
    assert pen.misses == [("予想", frozenset({Miss.NUMBER, Miss.WORD}))] * 2


@pytest.mark.parametrize("level", [Level.CAREFUL, Level.LIGHT])
def test_50ドルか80ドルの線を超えたら書き直しは1回まで(level: Level) -> None:
    rude = _draft(say=_cited("勝つンゴ"))
    with pytest.raises(DroppedWritingError, match="2回書いて"):
        _predict(rude, rude, level=level)


def test_別のAIの口調の直しを当てる() -> None:
    fixes = [{"place": "say", "before": "たぶんな", "after": "知らんけど"}]
    written, _ = _predict(_draft(), {**CLEAN, "fixes": fixes}, CLEAN)
    assert written.writing.say.text == "3-2で港町や\n知らんけど"


@pytest.mark.parametrize(
    ("before", "after"), [("たぶんな", "防御率9.99"), ("ない言葉", "知らんけど")]
)
def test_直しで崩れるか当てられなければ書き直させる(before: str, after: str) -> None:
    fixes = [{"place": "say", "before": before, "after": after}]
    _, claude = _predict(_draft(), {**CLEAN, "fixes": fixes}, _draft(), CLEAN)
    assert len(claude.calls) == 4


def test_直した言葉の食い違いも別のAIに見せる() -> None:
    fixes = [{"place": "say", "before": "たぶんな", "after": "架空選手が打つわ"}]
    wrong = {**CLEAN, "mismatches": [{"place": "say", "why": "材料にない選手"}]}
    _, claude = _predict(_draft(), {**CLEAN, "fixes": fixes}, wrong, _draft(), CLEAN)
    assert "架空選手が打つわ" in _sent(claude, 2)
    assert "材料にない選手" in _sent(claude, 3)


@pytest.mark.parametrize(
    ("changed", "found"),
    [
        ({"theory": "先発の勢い理論"}, "もう使った"),
        ({"theory": " "}, "theory が空"),
        ({"home_runs": 2, "visitor_runs": 3}, "計算と逆にできない"),
        ({"home_runs": 5, "visitor_runs": 0}, "スコアを振った理由がない"),
        ({"home_runs": -1}, "得点が0より小さい"),
        ({"reasons": []}, "reasons か sections が空"),
        ({"closing": _cited("あ" * 800)}, "合わせて"),
        (
            {"reasons": [{"favors": "visitor", "title": "x", "note": "x", "facts": ["f1"]}]},
            "有利なほうが、根拠の材料と合わない",
        ),
        (
            {"reasons": [REASONLESS]},
            "根拠の材料がない",
        ),
        (
            {"sections": [{"title": "x", "body": "x", "facts": ["f2"], "figure": "f2"}]},
            "図はない",
        ),
        ({"say": _cited("勝つわ", "f9")}, "材料「f9」はない"),
    ],
)
def test_決まりに合わない予想は書き直させる(changed: dict[str, object], found: str) -> None:
    _, claude = _predict(_draft(**changed), _draft(), CLEAN)
    assert found in _sent(claude, 1)


def test_振った予想にはわけを付けて返す() -> None:
    swung = _draft(
        home_runs=4,
        visitor_runs=0,
        basis=["starter"],
        reason=_cited("防御率1.50なら完封やろ", "f1"),
        say=_cited("完封や"),
        closing=_cited("4-0や"),
        fan_home=_cited("4-0は夢見すぎ"),
    )
    written, _ = _predict(swung, CLEAN)
    assert written.why == Line("防御率1.50なら完封やろ", NPB)
    assert written.pick.reason == "防御率1.50なら完封やろ"


def test_AIが使えなければすぐにあきらめる() -> None:
    with pytest.raises(UnusableReplyError):
        _predict(TimeoutError("x"))


CLOSE = replace(
    BRIEF,
    chance=Chance(50, 45, 5),
    edges={Material.FORM: Side.VISITOR, Material.BULLPEN: Side.VISITOR},
)


@pytest.mark.parametrize(("home_runs", "used"), [(1, {"form", "bullpen"}), (2, set())])
def test_計算と逆か引き分けの予想にはわけを残す(home_runs: int, used: set[str]) -> None:
    score = f"{home_runs}-2"
    draft = _draft(
        home_runs=home_runs,
        used=["form", "bullpen"],
        reason=_cited("7勝3敗の勢いやろ", "f2"),
        say=_cited(f"{score}や"),
        closing=_cited(f"{score}や"),
        fan_home=_cited(f"{score}は嫌や"),
    )
    written = predict(Pen(ScriptedClaude(draft, CLEAN).client, Book()), CLOSE)
    assert written.why == Line("7勝3敗の勢いやろ", NPB)
    assert written.pick.used == used


def test_計算どおりで振っていない予想にはわけと材料を残さない() -> None:
    draft = _draft(reason=_cited("なんとなくや"), used=["form"], basis=["starter"])
    written, _ = _predict(draft, CLEAN)
    assert written.why is None
    assert not (written.pick.reason)
    assert not (written.pick.used)
    assert not (written.pick.basis)


def test_別のAIが見つけた挙げ忘れの取得元も付ける() -> None:
    cited = {**CLEAN, "uncited": [{"place": "teaser", "facts": ["f3"]}]}
    written, _ = _predict(_draft(), cited)
    assert written.writing.teaser.sources == {Source.NPB, Source.BASEMENT}


def test_直したあとの長さも見る() -> None:
    fixes = [{"place": "closing", "before": "勝ち", "after": "勝ち" + "や" * 800}]
    _, claude = _predict(_draft(), {**CLEAN, "fixes": fixes}, _draft(), CLEAN)
    assert "合わせて" in _sent(claude, 2)


def test_直したせいで一言の数字が消えたら書き直させる() -> None:
    good = {"comment": _cited("山里、7勝3敗は強すぎやろ", "f2")}
    fix = {"place": "comment", "before": "7勝3敗は強すぎやろ", "after": "優勝は決定や"}
    claude = ScriptedClaude(good, {**CLEAN, "fixes": [fix]}, good, CLEAN)
    comment(Pen(claude.client, Book()), CommentBrief("セ・リーグ", FACTS))
    assert "数字がない" in _sent(claude, 2)
    assert "決まったと書いている" in _sent(claude, 2)


RESULT = ResultBrief(MATCHUP, Score(home=3, visitor=2), Score(home=1, visitor=6), Mark.MISS, FACTS)


def _result(**changed: object) -> dict[str, object]:
    return {
        "headline": _cited("すまん、外した"),
        "points": [{"label": "先発の読みは外れ", "hit": False, "facts": ["f1"]}],
        "body": _cited("外れや\n1-6は草\n*5点差* って何"),
        "fan_home": _cited("1-6はつらい"),
        "fan_visitor": _cited("6点取ったぞ"),
        **changed,
    }


def test_答え合わせを結果の数字と突き合わせて返す() -> None:
    claude = ScriptedClaude(_result(body=_cited("1-7で負け")), _result(), CLEAN)
    writing = review(Pen(claude.client, Book()), RESULT)
    assert writing.headline.text == "すまん、外した"
    assert not writing.points[0].hit
    assert "「1-7」が" in _sent(claude, 1)
    assert "勝敗もスコアも外れ" in _sent(claude, 0)
    assert "points0×" in _sent(claude, 2)


def test_言い訳は500字まで() -> None:
    claude = ScriptedClaude(_result(body=_cited("あ" * 501)), _result(), CLEAN)
    review(Pen(claude.client, Book()), RESULT)
    assert "500字まで" in _sent(claude, 1)


PITCHES = (Fact("f1", "最後の球はフォーク、138km", frozenset({Source.NPB, Source.SPORTSNAVI})),)
EXTRA = ExtraBrief(MATCHUP, PITCHES, "すまん、外した")


@pytest.mark.parametrize("cited", [("f1",), ()])
def test_おまけの一言には必ずスポーツナビの印が付く(cited: tuple[str, ...]) -> None:
    claude = ScriptedClaude({"extra": _cited("あのフォークは打てん", *cited)}, CLEAN)
    assert extra(Pen(claude.client, Book()), EXTRA) == Line(
        "あのフォークは打てん", PITCHES[0].sources
    )
    assert "すまん、外した" in _sent(claude, 0)


@pytest.mark.parametrize(
    ("text", "found"), [("150kmや", "「150」が"), (f"138km{'あ' * 80}", "80字まで")]
)
def test_おまけの一言も数字と長さを確かめる(text: str, found: str) -> None:
    good = {"extra": _cited("138kmやぞ", "f1")}
    claude = ScriptedClaude({"extra": _cited(text, "f1")}, good, CLEAN)
    extra(Pen(claude.client, Book()), EXTRA)
    assert found in _sent(claude, 1)


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("山里が強い", "数字がない"),
        ("7勝3敗で優勝は決まったわ", "決まったと書いている"),
        (f"7勝3敗{'あ' * 80}", "80字まで"),
    ],
)
def test_一言は数字を入れ決まったと早まらない(text: str, found: str) -> None:
    good = {"comment": _cited("山里、7勝3敗は強すぎやろ", "f2")}
    claude = ScriptedClaude({"comment": _cited(text, "f2")}, good, CLEAN)
    written = comment(Pen(claude.client, Book()), CommentBrief("セ・リーグ", FACTS, ("前の話",)))
    assert written == Line("山里、7勝3敗は強すぎやろ", NPB)
    assert found in _sent(claude, 1)
    assert "前の話" in _sent(claude, 0)
