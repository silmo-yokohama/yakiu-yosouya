# 仕様: PRC-materials, PRC-notes, PRC-pick
"""架空の試合から、材料の文と有利なほうを出す。"""

from dataclasses import replace
from datetime import date, timedelta

import pytest

from tests.records import OPENING, pitching, play, record
from yakiu.domain.awards import Award
from yakiu.domain.careers import Career, ClubYear
from yakiu.domain.duels import Ledger, PastGame, PitcherYear
from yakiu.domain.estimate import Estimate, Material, Part
from yakiu.domain.forecast import Forecast
from yakiu.domain.game import (
    Competition,
    DayPlan,
    Decision,
    GameKey,
    GameRecord,
    Kind,
    MoveKind,
    Outing,
    RosterMove,
    Side,
    Starter,
    Status,
)
from yakiu.domain.lineup import Batter
from yakiu.domain.materials import (
    Earlier,
    Materials,
    absent_of,
    day_text,
    innings_text,
    lineup_rows,
    materials_of,
    rate_text,
)
from yakiu.domain.odds import score_odds

KEY = GameKey(OPENING + timedelta(days=70), "db", "c", 9)
PLAN = DayPlan(
    KEY,
    "見本",
    (
        Starter(KEY.game_id, Side.HOME, "先発甲", "先発甲"),
        Starter(KEY.game_id, Side.VISITOR, "先発乙", "先発乙"),
    ),
)
FORECAST = Forecast(
    Estimate(
        3.5,
        (
            Part(Material.TEAM, 0.3, 0.0),
            Part(Material.STARTER, 0.01, 0.0),
            # まだ計算していない欠場は、いつも0で入ってくる
            Part(Material.ABSENCE, 0.0, 0.0),
        ),
    ),
    score_odds(3.81, 3.5),
    includes_last_season=True,
)


def _materials(
    *past: GameRecord, moves: tuple[RosterMove, ...] = (), forecast: Forecast = FORECAST
) -> Materials:
    lineups = {Side.HOME: [Batter("選手1", "選手1", doubtful=False)]}
    return materials_of(PLAN, past, moves, forecast, lineups)


def _texts(found: Materials) -> str:
    return "\n".join(x.text for x in found.facts)


def test_計算の結果を点で書き互角を分ける() -> None:
    text = _texts(_materials())
    assert "得点の見込み（昨季を含む）: DeNA 3.8点、広島 3.5点" in text
    assert "チームの力: DeNAが0.30点有利" in text
    assert "先発と相手打線: 互角" in text
    # 欠場はまだ計算していないので、互角とも書かない
    assert "欠場" not in text


@pytest.mark.parametrize(
    ("home", "visitor", "text"), [(0.0, -0.2, "DeNAが0.20点有利"), (-0.1, 0.0, "広島が0.10点有利")]
)
def test_欠場はどちらかの増減を計算したら書く(home: float, visitor: float, text: str) -> None:
    parts = (*FORECAST.estimate.parts[:2], Part(Material.ABSENCE, home, visitor))
    forecast = replace(FORECAST, estimate=Estimate(3.5, parts))
    assert f"欠場と代わりの選手: {text}" in _texts(_materials(forecast=forecast))


def test_勝ちの多いほうを相性と調子で有利と見る() -> None:
    # 対戦は広島の2勝1敗。直近10試合は DeNA が8勝2敗、広島が2勝8敗
    past = [
        *(record(10 + x, "db", "t", (5, 3)) for x in range(7)),
        *(record(10 + x, "c", "t", (3, 5)) for x in range(7)),
        record(1, "db", "c", (1, 3)),
        record(2, "db", "c", (1, 3)),
        record(3, "db", "c", (5, 3)),
    ]
    found = _materials(*past)
    assert found.edges[Material.MATCHUP] is Side.VISITOR
    assert found.edges[Material.FORM] is Side.HOME
    assert "今季の対戦成績: DeNAから見て1勝2敗。得点はDeNA 7点、広島 9点" in _texts(found)
    assert "直近10試合の勝敗: DeNA 8勝2敗（得点42点、失点30点）、広島 2勝8敗" in _texts(found)


def test_試合の数がそろうまでは調子と救援の有利を決めない() -> None:
    past = [record(x, team, "t", (1, 0)) for x in range(10) for team in ("db", "c")]
    both = {Material.FORM, Material.BULLPEN}
    # 1試合足りないだけで、勝ち数も投げた回も、その分だけ違って見える
    assert Material.FORM not in _materials(*past[1:]).edges
    assert not both & _materials(*past[:9]).edges.keys()


def test_調子は直近10試合だけを見る() -> None:
    old = [record(x, "db", "t", (1, 0)) for x in range(5)]
    new = [record(x + 10, "db", "t", (0, 1)) for x in range(10)]
    assert "DeNA 0勝10敗" in _texts(_materials(*old, *new, record(30, "c", "t", (1, 0))))


def test_救援は投げた回の少ないほうに余力がある() -> None:
    # record の救援は1試合に3回を投げる。DeNA は、最後の試合だけ救援を使っていない
    past = [record(x, team, "t", (1, 0)) for x in range(5) for team in ("db", "c")]
    assert Material.BULLPEN not in _materials(*past).edges
    rested = replace(past[8], pitching=tuple(x for x in past[8].pitching if x.line_no == 1))
    found = _materials(*past[:8], rested, past[9])
    assert found.edges[Material.BULLPEN] is Side.HOME
    assert "DeNAは直近5試合でのべ4人、12回、0失点" in _texts(found)


@pytest.mark.parametrize(("games", "shown"), [(4, False), (5, True)])
def test_曜日は両チームとも5試合から見る(games: int, *, shown: bool) -> None:
    past = [record(x * 7, "db", "t", (1, 0)) for x in range(games)]
    past += [record(x * 7, "l", "c", (1, 0)) for x in range(5)]
    found = _materials(*past)
    assert (Material.JINX in found.edges) is shown
    assert ("5試合で5勝0敗" in _texts(found)) is shown


def test_先発の今季と直近と中何日かを書く() -> None:
    text = _texts(_materials(record(63, "db", "t", (5, 2))))
    # 6回を自責点2なら、防御率は3.00
    assert "DeNAの先発 先発甲: 今季1試合に登板、0勝0敗、6回、防御率3.00" in text
    assert "中6日" in text


def test_先発の今日の相手との成績は2試合から書く() -> None:
    others = (record(1, "db", "t", (5, 4)), record(8, "db", "c", (1, 0)))
    versus = "DeNAの先発 先発甲の今季の広島戦"
    assert versus not in _texts(_materials(*others))
    found = _materials(*others, record(15, "c", "db", (2, 3), starters=("先発乙", "先発甲")))
    # 広島戦は12回で自責点2、阪神戦は6回で自責点4
    (fact,) = (x for x in found.facts if versus in x.text)
    assert "2試合に登板、0勝0敗、12回、防御率1.50" in fact.text
    assert fact.text.endswith("ほかの相手には6回で防御率6.00")
    assert (fact.favors, fact.material) == (None, Material.STARTER)


@pytest.mark.parametrize(
    ("decisions", "found"),
    [
        ((Decision.WIN, Decision.NONE), "勝敗は勝ち越し"),
        ((Decision.LOSS, Decision.NONE), "勝敗は負け越し"),
        ((Decision.WIN, Decision.LOSS), "勝敗は五分"),
        # 勝ち負けが付いていなければ、五分とも言わない
        ((Decision.NONE, Decision.NONE), None),
    ],
)
def test_今季の相手との勝敗も勝ち越しかをプログラムが書く(
    decisions: tuple[Decision, Decision], found: str | None
) -> None:
    games = []
    for day, decision in zip((1, 8), decisions, strict=True):
        game = record(day, "db", "c", (1, 0))
        lines = (
            replace(x, decision=decision) if x.player_id == "先発甲" else x for x in game.pitching
        )
        games.append(replace(game, pitching=tuple(lines)))
    (fact,) = (x for x in _materials(*games).facts if "先発甲の今季の広島戦" in x.text)
    assert found in fact.text if found else "勝敗は" not in fact.text


def test_ビジターの先発も書きほかの相手に投げていなければ比べない() -> None:
    (fact,) = (
        x
        for x in _materials(*(record(y, "db", "c", (1, 0)) for y in (1, 8))).facts
        if "広島の先発 先発乙の今季のDeNA戦: 2試合に登板" in x.text
    )
    assert "ほかの相手" not in fact.text


def test_前の年までの勝敗を話の材料に入れる() -> None:
    year = OPENING.year - 1
    won = PastGame("g", date(year, 5, 1), "db", "c", PLAN.place, 2, 1, "先発甲", "別の 投手")
    ledger = Ledger((won, won), (PitcherYear(year, "db", "先発甲", sure=True),))
    found = materials_of(PLAN, (), (), FORECAST, {}, earlier=Earlier(ledger))
    facts = [x for x in found.facts if "前の年まで" in x.text]
    assert [x.text.split(": ")[0] for x in facts] == [
        "DeNAの先発 先発甲の前の年までの広島戦",
        f"DeNAの先発 先発甲の前の年までの{PLAN.place}での試合",
        "前の年までの広島との対戦成績",
    ]
    assert all("2勝0敗" in x.text for x in facts)
    # 計算と逆にする理由には使わない
    assert {x.favors for x in facts} == {None}
    assert found.edges == materials_of(PLAN, (), (), FORECAST, {}).edges


def test_すぐ前の年の成績と相手との成績を話の材料に入れる() -> None:
    year = OPENING.year - 1
    line = replace(
        pitching(Side.HOME, 1, "先発甲", 18, 1), decision=Decision.WIN, hits=3, strikeouts=7
    )
    beaten = replace(line, decision=Decision.LOSS, earned_runs=4)
    outings = (
        *(Outing(year, "c", line), Outing(year, "c", line), Outing(year, "t", beaten)),
        # 2年前の登板と、ほかの投手の登板は数えない
        Outing(year - 1, "c", beaten),
        Outing(year, "c", replace(beaten, player_id="別の人")),
    )
    found = materials_of(PLAN, (), (), FORECAST, {}, earlier=Earlier(outings=outings))
    facts = [x for x in found.facts if f"{year}年" in x.text]
    assert [x.text for x in facts] == [
        f"DeNAの先発 先発甲の{year}年の成績: 3試合に登板、2勝1敗、18回、防御率3.00、21奪三振",
        (
            f"DeNAの先発 先発甲の{year}年の広島戦: 2試合に登板、2勝0敗、12回、防御率1.50、"
            "14奪三振、被安打6本。勝敗は勝ち越し。ほかの相手には6回で防御率6.00"
        ),
    ]
    assert {(x.favors, x.material) for x in facts} == {(None, Material.STARTER)}
    nameless = replace(PLAN, starters=tuple(replace(x, player_id=None) for x in PLAN.starters))
    found = materials_of(nameless, (), (), FORECAST, {}, earlier=Earlier(outings=outings))
    assert f"{year}年" not in _texts(found)
    one = Earlier(outings=outings[1:3])
    assert "広島戦" not in _texts(materials_of(PLAN, (), (), FORECAST, {}, earlier=one))


def test_先発とスタメンの表彰歴を話の材料に入れる() -> None:
    year = OPENING.year - 1
    plan = replace(PLAN, starters=tuple(replace(x, player_id="1") for x in PLAN.starters[:1]))
    awards = (Award(year, "1", "最多勝利投手賞"), Award(year, "2", "首位打者賞", "初受賞"))
    lineups = {
        Side.HOME: [Batter("2", "見本打者", doubtful=False)],
        Side.VISITOR: [Batter("3", "賞なし", doubtful=False)],
    }
    found = materials_of(plan, (), (), FORECAST, lineups, earlier=Earlier(awards=awards))
    facts = [x for x in found.facts if "表彰歴" in x.text]
    assert [x.text for x in facts] == [
        f"DeNAの先発 先発甲の表彰歴: {year}年 最多勝利投手賞",
        f"DeNAの見本打者の表彰歴: {year}年 首位打者賞（初受賞）",
    ]
    # 計算と逆にする理由には使わない
    assert {(x.favors, x.figure) for x in facts} == {(None, None)}
    assert found.edges == materials_of(plan, (), (), FORECAST, lineups).edges


def test_古巣と先発のドラフトを話の材料に入れる() -> None:
    year = OPENING.year - 1
    plan = replace(PLAN, starters=tuple(replace(x, player_id="1") for x in PLAN.starters[:1]))
    careers = {
        "1": Career("1", "2020年ドラフト2位", (ClubYear(year, "広島東洋"),), OPENING),
        "2": Career("2", "2021年ドラフト3位", (ClubYear(year, "広島東洋"),), OPENING),
        "3": Career("3", "", (ClubYear(year, "阪神"),), OPENING),
    }
    lineups = {Side.HOME: [Batter(x, f"打者{x}", doubtful=False) for x in ("2", "3", "4")]}
    found = materials_of(plan, (), (), FORECAST, lineups, earlier=Earlier(careers=careers))
    facts = [x for x in found.facts if "古巣" in x.text or "ドラフト" in x.text]
    assert [x.text for x in facts] == [
        "DeNAの先発 先発甲のドラフト: 2020年ドラフト2位",
        f"DeNAの先発 先発甲の古巣: 今日の相手の広島。1軍の成績がある年は{year}年",
        f"DeNAの打者2の古巣: 今日の相手の広島。1軍の成績がある年は{year}年",
    ]
    # 計算と逆にする理由には使わない
    assert {(x.favors, x.figure) for x in facts} == {(None, None)}
    assert found.edges == materials_of(plan, (), (), FORECAST, lineups).edges


def test_今日の相手にいたころの登板は相手との成績に数えない() -> None:
    before = [record(x, "c", "t", (1, 0)) for x in (1, 8)]
    assert "先発甲の今季の広島戦" not in _texts(_materials(*before))


def test_まだ投げていない先発は数字を作らない() -> None:
    assert "広島の先発 先発乙: 今季の登板なし" in _texts(_materials())


def test_打率の高い打者を直近5試合の打席から出す() -> None:
    plays = tuple(
        play(Side.HOME, x, 1, "選手1", Kind.SINGLE if x < 4 else Kind.GROUND_OUT) for x in range(10)
    )
    found = _materials(record(1, "db", "t", (1, 0), plays=plays))
    assert "直近1試合の打撃（打率の高い順）: 選手1 10打数4安打、打率.400" in _texts(found)
    assert not _has_hot(record(1, "db", "t", (1, 0), plays=plays[:9]))


def _has_hot(game: GameRecord) -> bool:
    return "打率の高い順" in _texts(_materials(game))


def test_スタメンの行は直近5試合の打率と今日の先発との成績を持つ() -> None:
    faced = [
        replace(play(Side.HOME, x, 1, "選手1", kind), pitcher_id="先発乙")
        for x, kind in enumerate((Kind.SINGLE, Kind.GROUND_OUT, Kind.WALK))
    ]
    # 6試合前の対戦。打率には数えず、今季の成績には数える
    past = [record(0, "db", "c", (1, 0), plays=tuple(faced))]
    past += [record(x, "db", "t", (1, 0)) for x in range(1, 5)]
    last = (play(Side.HOME, 0, 1, "選手2", Kind.SINGLE), play(Side.HOME, 1, 2, "選手3", Kind.WALK))
    past.append(record(5, "db", "t", (1, 0), plays=last))
    nine = [Batter(x, x, doubtful=x == "選手3") for x in ("選手1", "選手2", "選手3")]
    rows = lineup_rows(PLAN, {Side.HOME: nine}, past)[Side.HOME]
    assert [(x.name, x.recent_average, x.versus_starter, x.doubtful) for x in rows] == [
        ("選手1", None, "2打数1安打", False),
        ("選手2", 1.0, "対戦なし", False),
        # 四球だけなら打数は0
        ("選手3", None, "対戦なし", True),
    ]


def test_相手の先発がまだなら対戦なしにする() -> None:
    plan = replace(PLAN, starters=())
    rows = lineup_rows(plan, {Side.HOME: [Batter("選手1", "選手1", doubtful=False)]}, [])
    assert rows[Side.HOME][0].versus_starter == "対戦なし"


def test_抜けた選手にだけ理由か確認できずを付ける() -> None:
    day = KEY.game_date - timedelta(days=1)
    moves = (
        RosterMove(day, "db", MoveKind.REMOVED, "1", "見本 太郎", "投手", "右ひじの張り"),
        RosterMove(day, "db", MoveKind.REMOVED, "2", "見本 次郎", "捕手"),
        RosterMove(day, "db", MoveKind.REGISTERED, "3", "見本 三郎", "投手"),
    )
    when = day_text(day)
    assert (
        f"見本 太郎（投手）を{when}に抹消（報道による理由: 右ひじの張り）、"
        f"見本 次郎（捕手）を{when}に抹消（理由は確認できず）、見本 三郎（投手）を{when}に登録"
    ) in _texts(_materials(moves=moves)).splitlines()[-1]


def test_公示は直近1週間だけを載せる() -> None:
    def move(days: int, name: str) -> RosterMove:
        day = KEY.game_date - timedelta(days=days)
        return RosterMove(day, "db", MoveKind.REMOVED, name, name, "投手")

    text = _texts(_materials(moves=(move(8, "古い人"), move(7, "新しい人"), move(0, "今日の人"))))
    assert "新しい人（投手）" in text
    assert "古い人" not in text
    assert "今日の人" not in text


def test_抜けて戻っていない選手をチームごとに並べる() -> None:
    def move(days: int, name: str, kind: MoveKind, team: str = "db") -> RosterMove:
        return RosterMove(KEY.game_date - timedelta(days=days), team, kind, name, name, "投手")

    gone = move(7, "抜けた人", MoveKind.REMOVED)
    other = move(1, "相手の人", MoveKind.REMOVED, "c")
    moves = (
        move(8, "古い人", MoveKind.REMOVED),
        gone,
        move(5, "戻った人", MoveKind.REMOVED),
        move(2, "戻った人", MoveKind.REGISTERED),
        other,
        move(1, "別の試合の人", MoveKind.REMOVED, "t"),
        move(0, "今日の人", MoveKind.REMOVED),
    )
    assert absent_of(PLAN, moves) == {Side.HOME: (gone,), Side.VISITOR: (other,)}


@pytest.mark.parametrize(
    ("outs", "text"), [(18, "6回"), (16, "5回と3分の1"), (2, "3分の2回"), (0, "0回")]
)
def test_投球回の書き方(outs: int, text: str) -> None:
    assert innings_text(outs) == text


def test_打率は小数の下3桁で書く() -> None:
    assert rate_text(5, 16) == ".312"
    assert rate_text(3, 3) == "1.000"


def test_続きを別の日にやった試合は投げた日から中何日かを数える() -> None:
    # 10日目に始めて65日目に終わった試合より、63日目の先発のほうが新しい
    stopped = record(10, "db", "t", (1, 0), ended=65)
    text = _texts(_materials(stopped, record(63, "db", "g", (1, 0))))
    assert "中6日" in text
    assert "4月11日は6回で0失点、6月3日は6回で0失点" in text


def test_直近の材料にはクライマックスシリーズも数え今季の成績には入れない() -> None:
    season = [record(x, "db", "c", (1, 0)) for x in range(5)]
    climax = [record(60 + x, "db", "c", (0, 1), competition=Competition.CLIMAX) for x in range(4)]
    found = _materials(*season, *climax)
    text = _texts(found)
    assert "直近9試合の勝敗: DeNA 5勝4敗" in text
    assert "今季の対戦成績: DeNAから見て5勝0敗" in text
    assert "先発甲: 今季5試合に登板" in text
    assert "先発甲の直近3試合の先発: 6月1日は" in text
    assert "中6日" in text


def test_クライマックスシリーズだけで投げた先発も直近と中何日かを書く() -> None:
    text = _texts(_materials(record(63, "db", "t", (1, 0), competition=Competition.CLIMAX)))
    assert "先発甲: 今季の登板なし" in text
    assert "先発甲の直近1試合の先発: 6月3日は6回で0失点" in text
    assert "先発甲: 前の登板から中6日" in text


@pytest.mark.parametrize(("at_bats", "shown"), [(4, False), (5, True)])
def test_先発との成績は合わせて5打数から見る(at_bats: int, *, shown: bool) -> None:
    plays = tuple(
        replace(play(Side.HOME, x, 1, "選手1", Kind.SINGLE), pitcher_id="先発乙")
        for x in range(at_bats)
    )
    text = _texts(_materials(record(1, "db", "c", (1, 0), plays=plays)))
    assert ("先発乙との今季の成績: 合わせて5打数5安打" in text) is shown


@pytest.mark.parametrize(("games", "shown"), [(4, False), (5, True)])
def test_球場は5試合から見て有利なほうを決めない(games: int, *, shown: bool) -> None:
    found = _materials(*(record(x, "db", "t", (1, 0)) for x in range(games)))
    park = [x for x in found.facts if "DeNAの今季の見本" in x.text]
    assert bool(park) is shown
    assert all(x.favors is None for x in park)


def test_数が並んだ材料はどちらにも有利とせず引き分けも書く() -> None:
    past = [
        record(1, "db", "c", (1, 0)),
        record(2, "db", "c", (0, 1)),
        record(3, "db", "c", (2, 2)),
    ]
    found = _materials(*past)
    assert not {Material.MATCHUP, Material.FORM} & found.edges.keys()
    assert "DeNAから見て1勝1敗1分" in _texts(found)


def test_途中で止まった試合は数えない() -> None:
    assert "対戦成績" not in _texts(_materials(record(1, "db", "c", None, status=Status.CANCELLED)))
