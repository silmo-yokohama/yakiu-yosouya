# 仕様: PRC-standings
"""順位表の一言に使う、直近2週間の材料をまとめる。"""

from collections.abc import Iterator, Mapping, Sequence
from datetime import date, timedelta
from fractions import Fraction

from yakiu.domain.game import GameRecord
from yakiu.domain.materials import FORM_GAMES, NPB, tally_of
from yakiu.domain.season import COUNTED
from yakiu.domain.standings import (
    SEASON_GAMES,
    Outcome,
    Row,
    decided_ranks,
    results_of,
    standings,
)
from yakiu.domain.teams import SHORT_NAMES, League
from yakiu.domain.writing import Fact

# 一言に使ってよいのは、2週間以内のことだけ
SPAN = timedelta(days=14)
# これより短い続きは、連勝とも連敗とも言わない
STREAK = 2


def league_facts(
    games: Sequence[GameRecord], last_order: Sequence[str], league: League, day: date
) -> tuple[Fact, ...]:
    """games は、day までに終わった試合。last_order は、前の年の順位の順。"""
    counted = sorted(
        (x for x in games if x.status.has_result and x.competition in COUNTED),
        key=lambda x: (_ended(x), x.key.game_id),
    )
    rows, before, yesterday = (
        standings(results_of(x for x in counted if _ended(x) <= until), last_order, league)
        for until in (day, day - SPAN, day - timedelta(days=1))
    )
    gaps = {x.team: x.gap for x in before if x.games}
    # 前の日までに決まっていたことは、もう書かない
    told = decided_ranks(yesterday)
    fresh = {x: y for x, y in decided_ranks(rows).items() if x not in told}
    recent = [x for x in counted if _ended(x) > day - SPAN]
    outcomes = results_of(x for x in counted if _ended(x) <= day)
    return tuple(
        Fact(
            f"f{rank}",
            "。".join(
                [
                    *_texts(rank, row, recent, gaps, fresh),
                    *_streak([x.outcome for x in outcomes.get(row.team, ())]),
                ]
            ),
            NPB,
        )
        for rank, row in enumerate(rows, 1)
    )


def _ended(game: GameRecord) -> date:
    return game.ended_on or game.key.game_date


def _gap_text(gap: Fraction) -> str:
    return f"{float(gap):.1f}".removesuffix(".0")


def _texts(
    rank: int,
    row: Row,
    recent: Sequence[GameRecord],
    gaps: Mapping[str, Fraction],
    fresh: Mapping[str, int],
) -> Iterator[str]:
    draws = f"{row.draws}分" if row.draws else ""
    yield f"{rank}位 {SHORT_NAMES[row.team]}: {row.wins}勝{row.losses}敗{draws}"
    gap = f"首位と{_gap_text(row.gap)}ゲーム差"
    if row.team in gaps and gaps[row.team] != row.gap:
        gap += f"（2週間前は{_gap_text(gaps[row.team])}ゲーム差）"
    yield gap if rank > 1 else "首位"
    yield f"残り{max(0, SEASON_GAMES - row.games)}試合"
    mine = [x for x in recent if x.key.side_of(row.team)][-FORM_GAMES:]
    if mine:
        tally = tally_of(row.team, mine)
        yield (f"直近{tally.games}試合は{tally.text}、得点{tally.scored}点、失点{tally.allowed}点")
    if row.team in fresh:
        yield "優勝が決まった" if fresh[row.team] == 1 else f"{fresh[row.team]}位が決まった"


def _streak(outcomes: Sequence[Outcome]) -> Iterator[str]:
    """最後から続く勝ちか負け。引き分けは、続きを切らずに数えない。"""
    decided = [x for x in outcomes if x is not Outcome.DRAW]
    count = 0
    for one in reversed(decided):
        if one is not decided[-1]:
            break
        count += 1
    if count >= STREAK:
        yield f"{count}連{'勝' if decided[-1] is Outcome.WIN else '敗'}中"
