# 仕様: PRC-materials, PRC-backfill
# 設計: DAT-duels
"""投手が、相手チームごとに何勝何敗だったか。前の年までの分を、責任投手の記録から数える。"""

from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from math import comb

from yakiu.domain.scoring import Score

# 下の数は、どれも仮の値。決まりは PRC-materials
# 勝ち負けのついた試合がこれより少なければ、前の年までの相性を話にしない
DUEL_DECISIONS = 2
# 得意、苦手と言い切ってよい、勝ち負けのついた試合の数
SURE_DECISIONS = 6
# ほかの相手と同じ力でも、この割合より珍しい偏りのときだけ言い切る。
# 投手と相手の組は何百もあり、緩めると、たまたまの偏りをいくつも「得意」にしてしまう
SURE_CHANCE = 0.02
# ほかの相手への勝率を、五分に近づける試合の数。勝ち負けが少ない投手の勝率は、振れが大きいため
EVEN_GAMES = 10

GOOD = "得意と言ってよい"
BAD = "苦手と言ってよい"
UNSURE = "得意とも苦手とも言い切れない"

type WinLoss = tuple[int, int]


@dataclass(frozen=True, slots=True)
class Decided:
    """成立した1試合の、得点と責任投手。名前は、日程のページの短い書き方。引き分けは空。"""

    home: str
    visitor: str
    score: Score
    winner: str
    loser: str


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
    # 相手チームごとの勝ちと負け。同じ名字の投手と分けられないか、1年の合計と合わない年は空
    duels: Mapping[str, WinLoss] | None


def _total(pairs: Iterable[Sequence[int]]) -> WinLoss:
    rows = list(pairs)
    return sum(x[0] for x in rows), sum(x[1] for x in rows)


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


def pitcher_years(
    season: int, games: Iterable[Decided], totals: Mapping[str, Sequence[YearTotal]]
) -> tuple[PitcherYear, ...]:
    """1年分を数える。totals は、球団ごとの投手の一覧。"""
    counts: defaultdict[tuple[str, str], defaultdict[str, list[int]]] = defaultdict(
        lambda: defaultdict(lambda: [0, 0])
    )
    names = {team: [x.name for x in rows] for team, rows in totals.items()}
    for game in games:
        if game.score.home == game.score.visitor:
            continue
        home_won = game.score.home > game.score.visitor
        won, lost = (game.home, game.visitor) if home_won else (game.visitor, game.home)
        for column, (team, other, short) in enumerate(
            ((won, lost, game.winner), (lost, won, game.loser))
        ):
            if name := full_name(short, names[team]):
                counts[team, name][other][column] += 1
    return tuple(
        PitcherYear(season, team, row.name, _checked(counts[team, row.name], row))
        for team, rows in totals.items()
        for row in rows
    )


def _checked(found: Mapping[str, Sequence[int]], total: YearTotal) -> Mapping[str, WinLoss] | None:
    """1年の合計が、球団の成績の表と合うときだけ返す。"""
    if _total(found.values()) != (total.wins, total.losses):
        return None
    return {team: (x[0], x[1]) for team, x in found.items()}


def duel_text(
    years: Iterable[PitcherYear], season: int, team: str, name: str, opponent: str
) -> str | None:
    """season より前の年の、opponent との勝ち負け。話にできる数がなければ空。"""
    known = list(years)
    before = [x for x in known if x.season < season]
    if not before:
        return None
    # 昨季の試しでは名前が短い。その年の球団の一覧から、正しい名前に直す
    mates = [x.name for x in known if (x.season, x.team) == (season, team)]
    whole = full_name(name, mates) if mates else name
    if whole is None:
        return None
    own = [x for x in before if _tight(x.name) == _tight(whole)]
    by_year: dict[int, WinLoss] = {}
    others = (0, 0)
    for year in own:
        if year.duels is None:
            # 1年でも分からない年があれば、通した勝ち負けは言えない
            return None
        for faced, (wins, losses) in year.duels.items():
            if faced == opponent:
                old = by_year.get(year.season, (0, 0))
                by_year[year.season] = _total((old, (wins, losses)))
            else:
                others = _total((others, (wins, losses)))
    won, lost = _total(by_year.values())
    if won + lost < DUEL_DECISIONS:
        return None
    seasons = [x.season for x in own]
    first, last = min(seasons), max(seasons)
    span = f"{first}年" if first == last else f"{first}年から{last}年まで"
    each = "、".join(f"{x}年は{w}勝{y}敗" for x, (w, y) in sorted(by_year.items()))
    return (
        f"{span}で{won}勝{lost}敗（救援の試合も含む）。{each}。{verdict(by_year.values(), others)}"
    )


def verdict(years: Collection[WinLoss], others: WinLoss) -> str:
    """得意、苦手と言い切ってよいか。others は、ほかの相手への勝ちと負け。"""
    won, lost = _total(years)
    games = won + lost
    if games < SURE_DECISIONS:
        return UNSURE
    usual = (others[0] + EVEN_GAMES / 2) / (sum(others) + EVEN_GAMES)
    # 年で傾向が違えば、通した数が偏っていても言い切らない
    if all(w >= y for w, y in years) and _at_least(won, games, usual) < SURE_CHANCE:
        return GOOD
    if all(w <= y for w, y in years) and _at_least(lost, games, 1 - usual) < SURE_CHANCE:
        return BAD
    return UNSURE


def _at_least(count: int, games: int, rate: float) -> float:
    """1試合あたり rate で起きることが、games 試合のうち count 回以上起きる確率。"""
    return sum(
        comb(games, x) * rate**x * (1 - rate) ** (games - x) for x in range(count, games + 1)
    )
