# 仕様: PRC-results, PRC-trouble
from dataclasses import replace

from tests.records import batting, nine, play, record
from yakiu.domain.game import DayPlan, InningRuns, Kind, Side, Starter
from yakiu.domain.lineup import Batter
from yakiu.domain.materials import duel_head, ground_head, last_year_head, versus_head
from yakiu.domain.recap import recap_of
from yakiu.domain.source import Source
from yakiu.domain.writing import Fact, Reason


def test_答え合わせの材料に先発の変更と試合前の読みを入れる() -> None:
    plays = (
        play(Side.HOME, 1, 1, "選手1", Kind.HOME_RUN),
        play(Side.HOME, 2, 1, "選手1", Kind.SINGLE),
    )
    game = record(
        70,
        "db",
        "c",
        (1, 3),
        starters=("代わりの人", "先発乙"),
        lines=batting(Side.HOME, nine()),
        plays=plays,
    )
    reason = Reason(Side.HOME, "先発がええ", "防御率2.10やぞ", frozenset())
    lineups = {
        Side.HOME: [Batter("選手1", "選手1", doubtful=False), Batter("x", "x", doubtful=False)]
    }
    plan = DayPlan(
        game.key,
        "見本",
        (
            Starter(game.key.game_id, Side.HOME, "先発甲", "先発甲"),
            Starter(game.key.game_id, Side.VISITOR, "先発乙", "先発乙"),
        ),
    )
    text = "\n".join(x.text for x in recap_of(game, plan, lineups, [reason], []))
    assert "DeNAは先発が変更。予告は先発甲、実際は代わりの人" in text
    assert "広島は先発が変更" not in text
    assert "DeNAの選手1が1回に先頭打者本塁打" in text
    assert "DeNAの選手1は2安打" in text
    assert "DeNAのスタメンの予測: 2人中1人が当たり" in text
    assert "試合前の読み（DeNAが有利と見た）: 先発がええ。防御率2.10やぞ" in text


def test_予告どおりに投げた先発だけ相手との成績を入れる() -> None:
    game = record(70, "db", "c", (1, 3), starters=("代わりの人", "先発乙"))
    game_id = game.key.game_id
    home = Starter(game_id, Side.HOME, "先発甲", "先発甲")
    visitor = Starter(game_id, Side.VISITOR, "先発乙", "先発乙")
    plan = DayPlan(game.key, "見本", (home, visitor))
    before = [
        Fact(f"f{i}", f"{versus_head(plan, x)}: 3試合に登板", frozenset({Source.NPB}))
        for i, x in enumerate(plan.starters, 1)
    ]
    before += [
        Fact("f4", f"{head(plan, x)}: 2勝1敗", frozenset({Source.NPB}))
        for head in (last_year_head, duel_head, ground_head)
        for x in plan.starters
    ]
    other = Fact("f3", "広島の先発 先発乙: 前の登板から中6日", frozenset({Source.NPB}))
    found = [x for x in recap_of(game, plan, {}, [], [*before, other]) if "試合前まで" in x.text]
    assert [x.text for x in found] == [
        "試合前までの成績。広島の先発 先発乙の今季のDeNA戦: 3試合に登板",
        f"試合前までの成績。広島の先発 先発乙の{game.key.game_date.year - 1}年のDeNA戦: 2勝1敗",
        "試合前までの成績。広島の先発 先発乙の前の年までのDeNA戦: 2勝1敗",
        "試合前までの成績。広島の先発 先発乙の前の年までの見本での試合: 2勝1敗",
    ]
    assert found[0].sources == {Source.NPB}


def test_場面と記録と点を取られた救援を入れる() -> None:
    plays = tuple(play(Side.HOME, i, i, "選手1", Kind.SINGLE) for i in (2, 3, 4))
    game = record(70, "db", "c", (0, 3), lines=batting(Side.HOME, nine()), plays=plays)
    first, second, *rest = game.pitching
    game = replace(
        game,
        innings=(InningRuns(Side.VISITOR, 8, 3),),
        pitching=(replace(first, strikeouts=10), replace(second, runs=2), *rest),
    )
    text = "\n".join(x.text for x in recap_of(game, DayPlan(game.key, "見本"), {}, [], []))
    assert "8回表に広島が3点を取って先制。スコアは 0-3" in text
    assert "DeNAの先発甲の記録: 2桁奪三振" in text
    assert "DeNAの選手1の記録: 猛打賞" in text
    assert "DeNAの救援 救援dbchome: 3回を0安打2失点" in text
    # 点を取られていない救援は、人数だけにまとめる
    assert "広島の救援 " not in text
