# 仕様: PRC-lineup
from collections.abc import Sequence
from datetime import timedelta

from tests.records import FIELD, OPENING, batting, nine, record
from yakiu.domain.game import GameRecord, MoveKind, RosterMove, Side, Status
from yakiu.domain.lineup import Matchup, predict_lineup, removed_players

TODAY = Matchup("t", "先発甲", "今日の相手")


def game(
    offset: int,
    players: Sequence[str],
    *,
    own: str = "ほかの先発",
    other: str = "ほかの相手",
    left: Sequence[int] = (),
) -> GameRecord:
    """阪神がホームの試合。"""
    lines = batting(Side.HOME, players, left) + batting(Side.VISITOR, ["相手"] * 9)
    return record(offset, "t", "g", (1, 0), starters=(own, other), lines=lines)


def names(past: Sequence[GameRecord], *moves: RosterMove, size: int = 9) -> list[str]:
    return [x.player_id for x in predict_lineup(TODAY, past, moves=moves, size=size)]


def move(offset: int, player: str, kind: MoveKind = MoveKind.REMOVED) -> RosterMove:
    return RosterMove(OPENING + timedelta(days=offset), "t", kind, player, player, "内野手")


def test_直近3試合で先発した回数が多い選手を選ぶ() -> None:
    past = [game(0, nine((2, "昔"))), game(1, nine((2, "新"))), game(2, nine()), game(3, nine())]
    assert names(past) == nine()


def test_同じ回数なら新しい試合に出た選手を先にする() -> None:
    past = [game(0, nine((2, "昔"))), game(1, nine((2, "中"))), game(2, nine((2, "新")))]
    assert names(past) == nine((2, "新"))


def test_その投手のときだけ先発する選手を足す() -> None:
    past = [game(0, nine((5, "左キラー")), other="今日の相手")]
    past += [game(x, nine()) for x in range(1, 6)]
    found = names(past)
    # 外れるのは、同じ守備位置の選手
    assert found == nine((5, "左キラー"))
    # 相手の先発がその投手でなければ足さない
    plain = predict_lineup(Matchup("t", "先発甲", "別の相手"), past)
    assert [x.player_id for x in plain] == nine()
    # 抹消されていれば足さない
    assert names(past, move(3, "左キラー")) == nine()


def test_捕手は今日の先発と組んだ回数が多い選手() -> None:
    past = [game(0, nine((1, "相棒")), own="先発甲"), *(game(x, nine()) for x in (1, 2, 3))]
    found = names(past)
    assert found == nine((1, "相棒"))
    # 組んだことがなければ、ふだんの捕手
    other = predict_lineup(Matchup("t", "新人", "今日の相手"), past)
    assert [x.player_id for x in other] == nine()


def test_組んだ回数が同じなら新しく組んだ捕手() -> None:
    past = [game(0, nine((1, "前")), own="先発甲"), game(1, nine((1, "後")), own="先発甲")]
    assert "後" in names(past)
    assert "前" not in names(past)


def test_抹消された選手を外し前の試合の選手で埋める() -> None:
    past = [game(0, nine((3, "代わり"))), *(game(x, nine()) for x in (1, 2, 3))]
    assert names(past, move(3, "選手3")) == nine((3, "代わり"))
    assert "相棒" not in names([game(0, nine((1, "相棒")), own="先発甲"), *past], move(3, "相棒"))


def test_登録し直された選手は外さない() -> None:
    back = [move(5, "選手3", MoveKind.REGISTERED), move(1, "選手3")]
    assert removed_players(back) == frozenset()
    assert removed_players(back[1:]) == {"選手3"}


def test_前の試合を途中で退いた選手に印を付ける() -> None:
    past = [game(0, nine(), left=[4]), game(1, nine(), left=[7])]
    doubtful = [x.player_id for x in predict_lineup(TODAY, past) if x.doubtful]
    # 前の前の試合で退いたことは見ない
    assert doubtful == ["選手7"]


def test_打席に立った投手は選ばない() -> None:
    lines = batting(Side.HOME, nine((9, "先発甲")), positions=(*FIELD[:8], "投"))
    past = [record(0, "t", "g", (1, 0), lines=lines)]
    assert names(past, size=8) == nine()[:8]
    # 9人目がどこにもいなければ、分かっている人数だけ
    assert names(past) == nine()[:8]


def test_ビジターの試合も同じように見る() -> None:
    lines = batting(Side.VISITOR, nine()) + batting(Side.HOME, ["相手"] * 9)
    assert names([record(0, "g", "t", (1, 0), lines=lines)]) == nine()


def test_前の試合がなければ空() -> None:
    assert names([]) == []
    assert names([record(0, "g", "c", (1, 0))]) == []
    assert names([record(0, "t", "g", None, status=Status.CANCELLED)]) == []
