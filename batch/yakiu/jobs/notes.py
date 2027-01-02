# 仕様: PRC-notes, PRC-morning, PRC-replay
# 設計: ARC-notes, DAT-absences, DAT-stories, DAT-kpts
"""朝の予定タスクが書いた離脱の理由、試合の因縁、KPT を受け取り、データベースに残す。"""

from collections.abc import Collection
from datetime import date

from yakiu.domain.notes import Notes
from yakiu.jobs.routine import asked_players
from yakiu.sources.fetch import Opener, open_page
from yakiu.sources.notes import read_notes, take_notes
from yakiu.store.database import Database
from yakiu.store.notes import save_absence, save_kpt, save_stories, without_kpt


def receive_notes(
    database: Database,
    morning: date,
    playing: Collection[str],
    opener: Opener = open_page,
) -> Notes | None:
    """morning の朝のファイルを受け取る。ファイルがないか、丸ごと捨てたら空。

    playing は、この朝に予想する試合。
    公示を取り込んだあと、データベースの公示から材料を作る前に呼ぶ。受け取れなくても、朝の予想は続ける。
    同じ朝に2回呼ぶと、前に受け取った理由と反省は、もう待っていないので捨てた数に入る。
    因縁は新しいファイルの分に入れ替え、なくなった分は消す。間違いを取り下げられるようにするため。
    """
    body = take_notes(morning, opener)
    if body is None:
        return None
    removed = {x.player_id: x.move_date for x in asked_players(database, morning)}
    played = without_kpt(database)
    notes = read_notes(body, morning, players=removed, games=played, playing=playing)
    if notes is None:
        return None
    for absence in notes.absences:
        save_absence(database, absence, removed[absence.player_id], morning)
    _keep_stories(database, notes, playing, morning)
    for kpt in notes.kpts:
        save_kpt(database, kpt, played[kpt.game_id], morning)
    return notes


def receive_stories(
    database: Database, day: date, playing: Collection[str], opener: Opener = open_page
) -> None:
    """再生する day の因縁だけを受け取る。

    理由と反省は受け取らない。その日より後の報道が、材料に混ざるため。ファイルがなければ何もしない。
    """
    body = take_notes(day, opener)
    if body is None:
        return
    notes = read_notes(body, day, players=(), games=(), playing=playing)
    if notes is not None:
        _keep_stories(database, notes, playing, day)


def _keep_stories(
    database: Database, notes: Notes, playing: Collection[str], found_on: date
) -> None:
    for game_id in playing:
        mine = [x for x in notes.stories if x.game_id == game_id]
        save_stories(database, game_id, mine, found_on)
