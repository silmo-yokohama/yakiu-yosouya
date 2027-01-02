# 仕様: PRC-materials, PRC-backfill
# 設計: DAT-past
"""前の年までの試合の結果から、投手の相手チーム別と球場別の勝敗、球団どうしの対戦成績を数える。"""

from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date

# 勝ち負けのついた試合がこれより少なければ、前の年までの勝敗を話にしない（PRC-materials。仮の値）
DUEL_DECISIONS = 2

type WinLoss = tuple[int, int]


@dataclass(frozen=True, slots=True)
class PastGame:
    """成立した公式戦の1試合。責任投手は、引き分けと、1人に決められないときは空。"""

    game_id: str
    day: date
    home: str
    visitor: str
    place: str
    home_runs: int
    visitor_runs: int
    winner: str = ""
    loser: str = ""

    @property
    def won(self) -> str:
        """勝った球団。引き分けは空。"""
        if self.home_runs == self.visitor_runs:
            return ""
        return self.home if self.home_runs > self.visitor_runs else self.visitor

    @property
    def lost(self) -> str:
        if not self.won:
            return ""
        return self.visitor if self.won == self.home else self.home


@dataclass(frozen=True, slots=True)
class YearTotal:
    """球団の成績の表にある、投手1人の1年の勝ち負け。名前は、名字と名前の間を空ける。"""

    name: str
    wins: int
    losses: int


@dataclass(frozen=True, slots=True)
class PitcherYear:
    """投手1人の1年。"""

    season: int
    team: str
    name: str
    # 試合から数えた勝ち負けが、球団の成績の表と合うか。合わない年の勝敗は使わない
    sure: bool


@dataclass(frozen=True, slots=True)
class Ledger:
    """前の年までの試合と、投手の一覧。"""

    games: tuple[PastGame, ...] = ()
    years: tuple[PitcherYear, ...] = ()


def _tight(name: str) -> str:
    return "".join(name.split())


def full_name(short: str, names: Collection[str]) -> str | None:
    """「東」「山﨑伊」のような短い書き方から、球団の中の1人を選ぶ。決められなければ空。"""
    wanted = _tight(short)
    exact = [x for x in names if _tight(x) == wanted]
    same_family = [x for x in names if x.split()[:1] == [wanted]]
    longer = [x for x in names if len(x.split()[0]) < len(wanted) and _tight(x).startswith(wanted)]
    for found in (exact, same_family, longer):
        if found:
            return found[0] if len(found) == 1 else None
    return None


def season_of(
    season: int, games: Iterable[PastGame], totals: Mapping[str, Sequence[YearTotal]]
) -> Ledger:
    """1年分の責任投手を姓名に直し、1年の合計が合うかを確かめる。totals は球団ごとの投手。"""
    names = {team: [x.name for x in rows] for team, rows in totals.items()}
    named = tuple(
        replace(
            x,
            winner=(x.won and full_name(x.winner, names[x.won])) or "",
            loser=(x.lost and full_name(x.loser, names[x.lost])) or "",
        )
        for x in games
    )
    counts: defaultdict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    for game in named:
        counts[game.won, game.winner][0] += 1
        counts[game.lost, game.loser][1] += 1
    years = tuple(
        PitcherYear(season, team, row.name, counts[team, row.name] == [row.wins, row.losses])
        for team, rows in totals.items()
        for row in rows
    )
    return Ledger(named, years)


def _own_years(ledger: Ledger, season: int, team: str, name: str) -> tuple[PitcherYear, ...]:
    """season より前の、その投手の年。1人に決められないか、合計の合わない年があれば空。"""
    # 昨季の試しでは名前が短い。その年の球団の一覧から、正しい名前に直す
    mates = [x.name for x in ledger.years if (x.season, x.team) == (season, team)]
    whole = full_name(name, mates) if mates else name
    if whole is None:
        return ()
    own = [x for x in ledger.years if x.season < season and _tight(x.name) == _tight(whole)]
    return tuple(own) if all(x.sure for x in own) else ()


def _tally(
    ledger: Ledger, own: Sequence[PitcherYear], opponent: str | None, place: str | None
) -> str | None:
    """通した勝敗と、年ごとの勝敗。opponent と place は、空なら絞らない。"""
    clubs = {(x.season, x.team): x.name for x in own}
    by_year: defaultdict[int, list[int]] = defaultdict(lambda: [0, 0])
    for game in ledger.games:
        if place is not None and game.place != place:
            continue
        year = game.day.year
        for column, (team, rival, pitcher) in enumerate(
            ((game.won, game.lost, game.winner), (game.lost, game.won, game.loser))
        ):
            if clubs.get((year, team)) == pitcher and opponent in (None, rival):
                by_year[year][column] += 1
    won, lost = (sum(x[i] for x in by_year.values()) for i in (0, 1))
    if won + lost < DUEL_DECISIONS:
        return None
    span = _span([x.season for x in own])
    each = "、".join(f"{x}年は{w}勝{y}敗" for x, (w, y) in sorted(by_year.items()))
    return f"{span}で{won}勝{lost}敗で{standing(won, lost)}（救援の試合も含む）。{each}"


def duel_text(ledger: Ledger, season: int, team: str, name: str, opponent: str) -> str | None:
    """season より前の年の、opponent との勝敗。話にできる数がなければ空。"""
    return _tally(ledger, _own_years(ledger, season, team, name), opponent, None)


def ground_text(ledger: Ledger, season: int, team: str, name: str, place: str) -> str | None:
    """season より前の年の、その球場での勝敗。話にできる数がなければ空。"""
    return _tally(ledger, _own_years(ledger, season, team, name), None, place)


def meeting_text(ledger: Ledger, season: int, team: str, rival: str) -> str | None:
    """season より前の年の、team から見た rival との対戦成績。前の年と、残っている年の通し。"""
    met = [x for x in ledger.games if x.day.year < season and {x.home, x.visitor} == {team, rival}]
    if not met:
        return None
    seasons = [x.day.year for x in met]
    last = [x for x in met if x.day.year == max(seasons)]
    texts = [f"{max(seasons)}年は{_series(last, team)}"]
    if min(seasons) < max(seasons):
        texts.append(f"{_span(seasons)}で{_series(met, team)}")
    return "。".join(texts)


def _series(games: Sequence[PastGame], team: str) -> str:
    won = sum(x.won == team for x in games)
    lost = sum(x.lost == team for x in games)
    return f"{won}勝{lost}敗{len(games) - won - lost}分で{standing(won, lost)}"


def _span(seasons: Collection[int]) -> str:
    first, last = min(seasons), max(seasons)
    return f"{first}年" if first == last else f"{first}年から{last}年まで"


def standing(won: int, lost: int) -> str:
    """どちらが多いかを、AI に比べさせずに伝える。「キラー」と呼ぶ根拠には足りない。"""
    if won == lost:
        return "五分"
    return "勝ち越し" if won > lost else "負け越し"
