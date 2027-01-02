# 仕様: PRC-morning, PRC-trouble
# 設計: DAT-games
from datetime import date, timedelta

import pytest

from tests.samples import DAY, TEAMS, empty_row, schedule_html, schedule_row
from yakiu.domain.game import ScheduledGame, Status
from yakiu.sources.npb_schedule import read_month, read_schedule, schedule_path
from yakiu.sources.page import PageError

NEXT = DAY + timedelta(days=1)
LATER = DAY + timedelta(days=2)


def read(html: str, day: date = DAY) -> tuple[ScheduledGame, ...]:
    return read_schedule(html, day, teams=TEAMS)


def test_その日の試合だけを読む() -> None:
    html = schedule_html(schedule_row(DAY, 4, (2, 1)), schedule_row(NEXT, 5))
    (game,) = read(html)
    assert (game.key.game_id, game.place, game.start_time) == (
        *("2031-05-03-kmm-ymn-04", "見本", "14:00"),
    )
    assert (game.home_runs, game.visitor_runs) == (2, 1)
    assert schedule_path(DAY) == "/games/2031/schedule_05_detail.html"


def test_責任投手を読みなければ空にする() -> None:
    html = schedule_html(
        schedule_row(DAY, 4, (2, 1), decided=("見本", "架空")), schedule_row(DAY, 5, (1, 1))
    )
    assert [(x.winner, x.loser) for x in read(html)] == [("見本", "架空"), ("", "")]


def test_月の試合を日付の順に全部読む() -> None:
    html = schedule_html(schedule_row(DAY, 4, (2, 1)), empty_row(NEXT), schedule_row(LATER, 5))
    games = read_month(html, DAY.replace(day=1), teams=TEAMS)
    assert [(game.key.game_date, game.key.round_no) for game in games] == [(DAY, 4), (LATER, 5)]


def test_ダブルヘッダーは2試合になる() -> None:
    games = read(schedule_html(schedule_row(DAY, 4), schedule_row(DAY, 5)))
    assert [game.key.round_no for game in games] == [4, 5]


@pytest.mark.parametrize(
    ("words", "status"), [("中止", Status.CANCELLED), ("ノーゲーム", Status.NO_GAME)]
)
def test_中止とノーゲームを読む(words: str, status: Status) -> None:
    assert read(schedule_html(schedule_row(DAY, 4, cancel=words)))[0].status is status


def test_知らない状態の試合は空の状態で返しほかの試合を止めない() -> None:
    games = read(schedule_html(schedule_row(DAY, 4, cancel="見本順延"), schedule_row(DAY, 5)))
    assert [game.status for game in games] == [None, Status.SCHEDULED]


def test_試合のない日と日程の外の日は空になる() -> None:
    html = schedule_html(empty_row(DAY), schedule_row(NEXT, 5))
    assert read(html) == ()
    assert read(html, DAY - timedelta(days=1)) == ()


def test_オールスターは読み飛ばす() -> None:
    assert read(schedule_html(schedule_row(DAY, 1).replace("kmm-ymn", "cl-pl"))) == ()


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("対戦カード", "カード"),
        ("2031年", "2030年"),
        ("kmm-ymn-04/", ""),
        ("kmm-ymn", "zzz-ymn"),
        ('id="date0503"', 'id="row1"'),
        ('class="place"', 'class="other"'),
        ("/scores/", "/games/"),
    ],
)
def test_ページの形が見本と違えば失敗する(before: str, after: str) -> None:
    html = schedule_html(schedule_row(DAY, 4, cancel="中止"))
    assert before in html
    with pytest.raises(PageError):
        read(html.replace(before, after))


def test_間の日の行が抜けていれば失敗する() -> None:
    html = schedule_html(empty_row(DAY), empty_row(DAY + timedelta(days=2)))
    with pytest.raises(PageError, match="行がない"):
        read(html, NEXT)
