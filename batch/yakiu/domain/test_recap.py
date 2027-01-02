# 仕様: PRC-results, PRC-trouble
from tests.records import batting, nine, play, record
from yakiu.domain.game import DayPlan, Kind, Side, Starter
from yakiu.domain.lineup import Batter
from yakiu.domain.recap import recap_of
from yakiu.domain.writing import Reason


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
    text = "\n".join(x.text for x in recap_of(game, plan, lineups, [reason]))
    assert "DeNAは先発が変更。予告は先発甲、実際は代わりの人" in text
    assert "広島は先発が変更" not in text
    assert "DeNAの選手1が1回に本塁打" in text
    assert "DeNAの選手1は2安打" in text
    assert "DeNAのスタメンの予測: 2人中1人が当たり" in text
    assert "試合前の読み（DeNAが有利と見た）: 先発がええ。防御率2.10やぞ" in text
