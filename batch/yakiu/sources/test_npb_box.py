# 仕様: PRC-trouble, PRC-results
# 設計: DAT-games, DAT-batting, DAT-plays, DAT-pitching
from datetime import date

import pytest

from tests.samples import (
    DAY,
    HOME,
    ONE_RUN,
    QUIET,
    TEAMS,
    Pitcher,
    Team,
    box_html,
    home_win,
    won,
)
from yakiu.domain.checks import problems
from yakiu.domain.game import Competition, Decision, GameRecord, Kind, Side, Status
from yakiu.domain.pairing import RecordError
from yakiu.sources.npb_box import NotFinishedError, box_path, read_box
from yakiu.sources.page import PageError


def read(html: str, ended_on: date = DAY) -> GameRecord:
    game = read_box(html, ended_on=ended_on, teams=TEAMS)
    assert problems(game) == ()
    return game


def test_9回の裏をしなかった試合を読む() -> None:
    game = read(home_win())
    assert game.key.game_id == "2031-05-03-kmm-ymn-04"
    assert (game.status, game.competition) == (Status.FINAL, Competition.REGULAR)
    assert (game.home_runs, game.visitor_runs, game.ended_on) == (1, 0, DAY)
    assert [x.inning for x in game.innings if x.side is Side.HOME] == list(range(1, 9))
    assert box_path(game.key) == "/scores/2031/0503/kmm-ymn-04/box.html"


def test_打席の結果と打点と方向を読む() -> None:
    plays = [x for x in read(home_win()).plays if x.side is Side.HOME]
    assert [(x.kind, x.direction, x.rbi) for x in plays[:3]] == [
        (Kind.WALK, "", 0),
        (Kind.SAC_BUNT, "投", 0),
        (Kind.DOUBLE, "右中", 1),
    ]


def test_途中で代わった投手と代打に打席を割り当てる() -> None:
    game = read(
        box_html(
            Team([QUIET] * 9, [Pitcher("先発", "●")], pinch=(1, 4)),
            Team([ONE_RUN, *[QUIET] * 7], [Pitcher("先発", "○", 20), Pitcher("抑え", "S")]),
        )
    )
    faced = [x.pitcher_id for x in game.plays if x.side is Side.VISITOR]
    assert (faced[19], faced[20]) == ("400", "401")
    assert [x.decision for x in game.pitching if x.side is Side.HOME] == [
        Decision.WIN,
        Decision.SAVE,
    ]
    first = [x for x in game.batting if x.side is Side.VISITOR and x.slot == 1]
    assert [(x.player_id, x.started) for x in first] == [("100", True), ("109", False)]
    assert [x.batter_id for x in game.plays if x.slot == 1 and x.side is Side.VISITOR] == [
        *("100", "109", "100"),
    ]


def test_サヨナラの試合を読む() -> None:
    game = read(box_html(Team([QUIET] * 9, won("●")), Team([*[QUIET] * 8, ONE_RUN], won("○"))))
    assert (game.status, game.home_runs) == (Status.FINAL, 1)
    assert [x.runs for x in game.innings if x.side is Side.HOME][-1] == 1


def test_ノーアウトのサヨナラの試合を読む() -> None:
    game = read(
        box_html(
            Team([QUIET] * 9, won("●")),
            Team([*[QUIET] * 8, (("右越本①",), 1)], won("○")),
        )
    )
    outs = [x.outs for x in game.pitching if x.side is Side.VISITOR]
    assert (outs, game.home_runs) == ([24], 1)


def test_延長で勝ち負けの付いた試合を読む() -> None:
    game = read(box_html(Team([*[QUIET] * 9, ONE_RUN], won("○")), Team([QUIET] * 10, won("●"))))
    assert (game.status, game.visitor_runs, game.home_runs) == (Status.FINAL, 1, 0)
    assert max(x.inning for x in game.innings) == 10


def test_打者が一巡した回を読む() -> None:
    big = (("中前安",) * 10 + ("三　振",) * 3, 5)
    game = read(box_html(Team([big, *[QUIET] * 8], won("○")), Team([QUIET] * 9, won("●"))))
    first = [x for x in game.plays if x.side is Side.VISITOR and x.inning == 1]
    assert [x.slot for x in first] == [1, 2, 3, 4, 5, 6, 7, 8, 9, 1, 2, 3, 4]


def test_延長で引き分けた試合を読む() -> None:
    game = read(box_html(Team([QUIET] * 12), Team([QUIET] * 12)))
    assert (game.status, game.home_runs, game.visitor_runs) == (Status.FINAL, 0, 0)
    assert max(x.inning for x in game.innings) == 12


@pytest.mark.parametrize("words", ["降雨コールドゲーム", "試合終了"])
def test_コールドゲームはそのスコアで成立した試合にする(words: str) -> None:
    game = read(
        box_html(Team([QUIET] * 6, won("●")), Team([ONE_RUN, *[QUIET] * 5], won("○")), status=words)
    )
    assert (game.status, game.home_runs, game.visitor_runs) == (Status.CALLED, 1, 0)
    assert game.status.has_result


@pytest.mark.parametrize(
    ("words", "status"),
    [("雨天のためノーゲーム", Status.NO_GAME), ("雨天のため中止", Status.CANCELLED)],
)
def test_中止とノーゲームは成績を残さない(words: str, status: Status) -> None:
    game = read(box_html(Team([ONE_RUN]), Team([QUIET]), status=words))
    assert (game.status, game.home_runs, game.batting) == (status, None, ())
    assert game.status.settled


@pytest.mark.parametrize("words", ["サスペンデッドゲーム", "雨天中止によりサスペンデッド"])
def test_続きありの試合は終わるまで結果を持たない(words: str) -> None:
    game = read(box_html(Team([ONE_RUN]), Team([QUIET]), status=words))
    assert (game.status, game.ended_on, game.plays) == (Status.SUSPENDED, None, ())
    assert not game.status.settled


def test_続きをやった試合は終わった日を持ち番号は変わらない() -> None:
    later = date(2031, 6, 10)
    game = read(home_win(), ended_on=later)
    assert (game.key.game_id, game.ended_on) == ("2031-05-03-kmm-ymn-04", later)


def test_ダブルヘッダーの2試合は別の番号になる() -> None:
    ids = {read(home_win(round_no=n)).key.game_id for n in (4, 5)}
    assert ids == {"2031-05-03-kmm-ymn-04", "2031-05-03-kmm-ymn-05"}


def test_知らない状態の試合は終わったことにしない() -> None:
    with pytest.raises(NotFinishedError):
        read(box_html(Team([QUIET]), Team([QUIET]), status="5回表"))


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("打点", "打点数"),
        ("投球回", "回数"),
        ('id="tablefix_b_p"', 'id="other"'),
        ("<td>計</td>", "<td>R</td>"),
        ("港町カモメーズ vs", "知らない球団 vs"),
        ("見本リーグ公式戦", "見本オープン戦"),
        ("【試合終了】", "試合終了"),
        ("/bis/players/100.html", "/players/100"),
        ("<th>8</th><td>&nbsp;</td>", "<th>8</th><td>.5</td>"),
    ],
)
def test_ページの形が見本と違えば失敗する(before: str, after: str) -> None:
    html = home_win()
    assert before in html
    with pytest.raises(PageError):
        read_box(html.replace(before, after), ended_on=DAY, teams=TEAMS)


def test_知らない打席の書き方は推測で読まない() -> None:
    with pytest.raises(RecordError, match="知らない"):
        read_box(home_win().replace("右中２①", "右中？①"), ended_on=DAY, teams=TEAMS)


@pytest.mark.parametrize(
    ("before", "after", "reason"),
    [
        (f"<th>{HOME}</th><td>1</td>", f"<th>{HOME}</th><td>0</td>", "回ごとの得点の合計"),
        ("○", "", "勝ち負けと合わない"),
        ("右中２①", "右中２", "打点"),
        ("右中２①", "右中本①", "被本塁打"),
        ("遊ゴロ", "遊　安", "安打"),
        ("<th>9</th><td>&nbsp;</td>", "<th>7</th><td>.2</td>", "投球回"),
    ],
)
def test_数字の合わない試合は理由が出る(before: str, after: str, reason: str) -> None:
    html = home_win()
    assert before in html
    game = read_box(html.replace(before, after, 1), ended_on=DAY, teams=TEAMS)
    assert any(reason in problem for problem in problems(game))


def test_打席の数と投手の対した打者の数が合わなければ止まる() -> None:
    with pytest.raises(RecordError, match="合わない"):
        read_box(
            home_win().replace("<td>10</td><td>27</td>", "<td>10</td><td>26</td>"),
            ended_on=DAY,
            teams=TEAMS,
        )
