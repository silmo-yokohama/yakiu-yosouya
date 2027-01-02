# 仕様: PRC-results, PRC-trouble
"""終わった試合の記録と、試合前の読みを、答え合わせの材料にまとめる。"""

from collections.abc import Iterator, Mapping, Sequence

from yakiu.domain.feats import batting_feats, home_run_word, pitching_feats
from yakiu.domain.game import HITS, DayPlan, GameRecord, Kind, PitchingLine, Side
from yakiu.domain.lineup import Batter
from yakiu.domain.materials import NPB, innings_text, renumbered, versus_head
from yakiu.domain.moments import moment_texts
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
    before: Sequence[Fact],
) -> tuple[Fact, ...]:
    """plan は、予想を出したときの予告先発の入ったもの。

    reasons は、公開した理由のまとめ。before は、予想に使った材料。
    """
    return renumbered(
        [
            *(Fact("", x, NPB) for x in _game_texts(game, plan, lineups)),
            *_versus(game, plan, before),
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
    yield from moment_texts(game)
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
    for line in relief:
        if line.runs:
            yield f"{_name(game, side)}の救援 {line.name}: {_line_text([line])}"
    for line in lines:
        if feats := "、".join(pitching_feats(game, line)):
            yield f"{_name(game, side)}の{line.name}の記録: {feats}"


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
                f"{play.inning}回に{home_run_word(play)}（打点{play.rbi}点）"
            )
    hits = {
        player: sum(x.side is side and x.batter_id == player and x.kind in HITS for x in game.plays)
        for player in names
    }
    for player, count in hits.items():
        if count >= MANY_HITS:
            yield f"{_name(game, side)}の{names[player]}は{count}安打"
        if feats := "、".join(batting_feats(game, side, player)):
            yield f"{_name(game, side)}の{names[player]}の記録: {feats}"


def _versus(game: GameRecord, plan: DayPlan, before: Sequence[Fact]) -> Iterator[Fact]:
    """予告どおりに投げた先発の、試合前までの相手との成績。"""
    thrown = game.starter_ids()
    for starter in plan.starters:
        if not starter.player_id or starter.player_id != thrown.get(starter.side):
            continue
        for fact in before:
            if fact.text.startswith(versus_head(plan, starter)):
                yield Fact("", f"試合前までの成績。{fact.text}", fact.sources)


def _reading(reason: Reason, game: GameRecord) -> Fact:
    better = f"{_name(game, reason.favors)}が有利" if reason.favors else "互角"
    return Fact(
        "", f"試合前の読み（{better}と見た）: {reason.title}。{reason.note}", reason.sources
    )
