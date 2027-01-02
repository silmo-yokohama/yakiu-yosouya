# 仕様: PRC-notes
# 設計: ARC-notes
"""朝の予定タスクが書く、離脱の理由、試合の因縁、KPT の形。"""

from dataclasses import dataclass
from enum import StrEnum


@dataclass(frozen=True, slots=True)
class Link:
    """出典。"""

    # 報道の名前。AI が書いたもので、住所と合うとは限らない
    name: str
    url: str
    # 住所から取った、サイトの入口の名前。先頭の www. は除く
    site: str


@dataclass(frozen=True, slots=True)
class Absence:
    """抜けた選手1人の、離脱の理由。"""

    player_id: str
    fact: str
    links: tuple[Link, ...]


@dataclass(frozen=True, slots=True)
class Story:
    """その日の1試合の因縁。古巣との対決、タイトル、過去の戦歴など。"""

    game_id: str
    fact: str
    links: tuple[Link, ...]


class TryState(StrEnum):
    """次に試すことの状態。"""

    NEXT = "次から使う"
    TRYING = "試し中"
    STOPPED = "試して、やめた"


@dataclass(frozen=True, slots=True)
class Try:
    text: str
    state: TryState


@dataclass(frozen=True, slots=True)
class Kpt:
    """1試合の反省。"""

    game_id: str
    keep: tuple[str, ...]
    problem: tuple[str, ...]
    tries: tuple[Try, ...]


@dataclass(frozen=True, slots=True)
class Notes:
    """1日ぶんの調べ物と反省。dropped は、捨てた理由、因縁、反省の数。"""

    absences: tuple[Absence, ...] = ()
    stories: tuple[Story, ...] = ()
    kpts: tuple[Kpt, ...] = ()
    dropped: int = 0
