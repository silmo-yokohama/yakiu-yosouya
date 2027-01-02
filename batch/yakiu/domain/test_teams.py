# 仕様: PRC-standings, PRC-materials
# 設計: DAT-games, DAT-careers
import re
from collections import Counter
from pathlib import Path

import pytest

from yakiu.domain.teams import (
    LEAGUE_NAMES,
    LEAGUE_OF,
    SHORT_NAMES,
    TEAMS,
    League,
    team_of_club,
)

# 同じページに並ぶので、画面の側と同じ呼び名にする
SCREEN = (Path(__file__).parents[3] / "src/domain/teams.ts").read_text(encoding="utf-8")


def test_どの球団にもリーグがある() -> None:
    assert set(LEAGUE_OF) == set(TEAMS.values())
    assert Counter(LEAGUE_OF.values()) == {League.CENTRAL: 6, League.PACIFIC: 6}


def test_球団の記号と呼び名とリーグは画面の側と同じ() -> None:
    rows = re.findall(r'^  (\w+): \{ name: "(.+?)", league: "(\w+)"', SCREEN, re.MULTILINE)
    assert {code: name for code, name, _ in rows} == SHORT_NAMES
    assert {code: league for code, _, league in rows} == LEAGUE_OF
    assert set(TEAMS.values()) == SHORT_NAMES.keys()


def test_リーグの呼び名は画面の側と同じ() -> None:
    rows = re.findall(r'^  (\w+): "(.+リーグ)",$', SCREEN, re.MULTILINE)
    assert dict(rows) == LEAGUE_NAMES


@pytest.mark.parametrize(
    ("club", "team"),
    [
        ("読売", "g"),
        ("横浜DeNA", "db"),
        ("横浜", "db"),
        ("西武", "l"),
        ("オリックス", "b"),
        ("近鉄", None),
        ("", None),
    ],
)
def test_経歴の球団の書き方から記号を引く(club: str, team: str | None) -> None:
    assert team_of_club(club) == team
