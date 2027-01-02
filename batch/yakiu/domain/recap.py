# 仕様: PRC-results, PRC-trouble
"""終わった試合の記録と、試合前の読みを、答え合わせの材料にまとめる。"""

from collections.abc import Iterator, Mapping, Sequence

from yakiu.domain.game import HITS, DayPlan, GameRecord, Kind, PitchingLine, Side
from yakiu.domain.lineup import Batter
from yakiu.domain.materials import NPB, innings_text, renumbered
from yakiu.domain.scoring import lineup_hits
from yakiu.domain.teams import SHORT_NAMES
from yakiu.domain.writing import Fact, Reason

# これだけ打った選手を、試合の場面として渡す
MANY_HITS = 2
_BOTH = (Side.HOME, Side.VISITOR)


def recap_of(
    game: GameRecord,
    plan: DayPlan,
    lineups: Mapping[Side, Sequence[Batter]],
    reasons: Sequence[Reason],
) -> tuple[Fact, ...]:
    """plan は、予想を出したときの予告先発の入ったもの。reasons は、公開した理由のまとめ。"""
    return renumbered(
        [
            *(Fact("", x, NPB) for x in _game_texts(game, plan, lineups)),
            *(_reading(x, game) for x in reasons),
        ]
    )


def _name(game: GameRecord, side: Side) -> str:
    return SHORT_NAMES[game.key.team_of(side)]


def _game_texts(
    game: GameRecord, plan: DayPlan, lineups: Mapping[Side, Sequence[Batter]]
) -> Iterator[str]:
    for side in _BOTH:
        scored = "、".join(
            f"{x.inning}回に{x.runs}点" for x in game.innings if x.side is side and x.runs
        )
        yield f"{_name(game, side)}の得点: {scored or 'なし'}"
    for side in _BOTH:
        yield from _pitching_texts(game, plan, side)
    for side in _BOTH:
        yield from _batting_texts(game, side)
        hits = lineup_hits([x.player_id for x in lineups.get(side, ())], game, side)
        if hits is not None and lineups.get(side):
            yield f"{_name(game, side)}のスタメンの予測: {len(lineups[side])}人中{hits}人が当たり"


def _pitching_texts(game: GameRecord, plan: DayPlan, side: Side) -> Iterator[str]:
    lines = sorted((x for x in game.pitching if x.side is side), key=lambda x: x.line_no)
    if not lines:
        return
    first, relief = lines[0], lines[1:]
    told = next((x for x in plan.starters if x.side is side), None)
    # 名前はページによって名字だけのことがあるので、番号で比べる（DAT-starters）
    if told and told.player_id and told.player_id != first.player_id:
        yield f"{_name(game, side)}は先発が変更。予告は{told.name}、実際は{first.name}"
    yield (
        f"{_name(game, side)}の先発 {first.name}: {_line_text([first])}、{first.strikeouts}奪三振"
    )
    if relief:
        yield f"{_name(game, side)}の救援: {len(relief)}人で{_line_text(relief)}"


def _line_text(lines: Sequence[PitchingLine]) -> str:
    return (
        f"{innings_text(sum(x.outs for x in lines))}を{sum(x.hits for x in lines)}安打"
        f"{sum(x.runs for x in lines)}失点"
    )


def _batting_texts(game: GameRecord, side: Side) -> Iterator[str]:
    names = {x.player_id: x.name for x in game.batting if x.side is side}
    for play in game.plays:
        if play.side is side and play.kind is Kind.HOME_RUN:
            yield (
                f"{_name(game, side)}の{names.get(play.batter_id, '')}が"
                f"{play.inning}回に本塁打（打点{play.rbi}点）"
            )
    hits = {
        player: sum(x.side is side and x.batter_id == player and x.kind in HITS for x in game.plays)
        for player in names
    }
    for player, count in hits.items():
        if count >= MANY_HITS:
            yield f"{_name(game, side)}の{names[player]}は{count}安打"


def _reading(reason: Reason, game: GameRecord) -> Fact:
    better = f"{_name(game, reason.favors)}が有利" if reason.favors else "互角"
    return Fact(
        "", f"試合前の読み（{better}と見た）: {reason.title}。{reason.note}", reason.sources
    )
