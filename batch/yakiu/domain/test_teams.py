# 仕様: PRC-standings
# 設計: DAT-games
from collections import Counter

from yakiu.domain.teams import LEAGUE_OF, TEAMS, League


def test_どの球団にもリーグがある() -> None:
    assert set(LEAGUE_OF) == set(TEAMS.values())
    assert Counter(LEAGUE_OF.values()) == {League.CENTRAL: 6, League.PACIFIC: 6}
