# 仕様: PRC-notes, PRC-results, PRC-stop
# 設計: ARC-notes, ARC-guards
"""次の朝の予定タスクに頼むこと（離脱の理由、試合の因縁、KPT）を、1つのファイルにする。"""

import json
from collections.abc import Iterable, Iterator, Mapping, Sequence
from datetime import date, timedelta

from yakiu.domain.game import RosterMove, ScheduledGame
from yakiu.domain.materials import MOVE_DAYS
from yakiu.domain.source import Source
from yakiu.domain.teams import SHORT_NAMES
from yakiu.jobs.site import Json
from yakiu.store.database import Database
from yakiu.store.notes import unexplained, without_kpt


def request_text(
    database: Database,
    morning: date,
    games: Sequence[Json],
    schedule: Iterable[ScheduledGame],
    switches: Mapping[Source, bool],
) -> str:
    """morning の朝に読むファイル。games は、ページに出した試合で、KPT を頼むのはこの中だけ。
    schedule は日程で、morning の日の試合だけ因縁を頼む。

    選手の一覧、先発、結果は、取得元の印がなくても NPB公式のもの。止まっていれば、何も頼まない。
    """
    if not switches[Source.NPB]:
        return _text(morning, [], [], [])
    waiting = without_kpt(database)
    stopped = {x.value for x, enabled in switches.items() if not enabled}
    players: list[Mapping[str, str]] = [
        {
            "playerId": x.player_id,
            "name": x.name,
            "team": SHORT_NAMES[x.team],
            "position": x.position,
            "removedOn": x.move_date.isoformat(),
        }
        for x in asked_players(database, morning)
    ]
    playing = [
        {
            "gameId": x.key.game_id,
            "home": SHORT_NAMES[x.key.home],
            "visitor": SHORT_NAMES[x.key.visitor],
            "park": x.place,
        }
        for x in schedule
        if x.key.game_date == morning
    ]
    asked = [x for x in games if x["id"] in waiting and not stopped & set(_sources_in(x))]
    return _text(morning, players, playing, asked)


def asked_players(database: Database, morning: date) -> tuple[RosterMove, ...]:
    """morning の朝に、理由を調べてもらう選手。受け取るのも、この中だけ。

    材料に使うのと同じ日数の公示から選ぶ。それより前に抜けた選手の理由は、予想に使わないため。
    """
    return unexplained(database, morning - timedelta(days=MOVE_DAYS), morning)


def _text(
    morning: date, players: Sequence[Json], playing: Sequence[Json], games: Sequence[Json]
) -> str:
    return json.dumps(
        {
            "date": morning.isoformat(),
            "players": players,
            "playing": playing,
            "games": games,
        },
        ensure_ascii=False,
    )


def _sources_in(value: object) -> Iterator[str]:
    """試合の中の、材料と文に付いた取得元。"""
    if isinstance(value, Mapping):
        for name, x in value.items():
            if name == "sources":
                yield from x
            else:
                yield from _sources_in(x)
    elif isinstance(value, list):
        for x in value:
            yield from _sources_in(x)
