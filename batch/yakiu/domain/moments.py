# 仕様: PRC-results
"""試合を左右した場面を、回ごとの得点と打席の結果から見つける。

走者の位置は記録にない。分かるのは塁にいる人数までなので、場面は満塁だけを数える。
"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from itertools import groupby

from yakiu.domain.game import (
    OUTS_PER_INNING,
    REGULATION,
    GameRecord,
    Kind,
    PlateAppearance,
    Side,
    leader,
)
from yakiu.domain.teams import SHORT_NAMES

BASES = 3
# 打席の結果で増えるアウトの数。ほかの結果では増えない
OUTS_MADE = {
    **dict.fromkeys(
        (
            *(Kind.GROUND_OUT, Kind.FLY_OUT, Kind.LINE_OUT, Kind.STRIKEOUT),
            *(Kind.SAC_BUNT, Kind.SAC_FLY),
        ),
        1,
    ),
    Kind.DOUBLE_PLAY: 2,
}
_WORDS = {
    Kind.SINGLE: "安打",
    Kind.DOUBLE: "二塁打",
    Kind.TRIPLE: "三塁打",
    Kind.HOME_RUN: "本塁打",
    Kind.GROUND_OUT: "ゴロ",
    Kind.ERROR: "失策",
    Kind.FIELDERS_CHOICE: "野選",
    Kind.SAC_BUNT: "犠打",
    Kind.SAC_BUNT_ERROR: "犠打と失策",
    Kind.SAC_BUNT_CHOICE: "犠打と野選",
    Kind.SAC_FLY: "犠飛",
    Kind.WALK: "押し出しの四球",
    Kind.INTENTIONAL_WALK: "押し出しの四球",
    Kind.HIT_BY_PITCH: "押し出しの死球",
}


@dataclass(frozen=True, slots=True)
class Loaded:
    """満塁の場面。runs は、そのあと同じ回に入った得点。"""

    side: Side
    inning: int
    outs: int
    runs: int
    # 満塁になったあとに投げた投手
    pitchers: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Turn:
    """得点で、勝ち負けの形が変わった回。"""

    side: Side
    inning: int
    runs: int
    what: str
    home: int
    visitor: int


def loaded_of(game: GameRecord) -> tuple[Loaded, ...]:
    """満塁になった回。同じ回に何度なっても、最初の1回だけ。"""
    runs = {(x.side, x.inning): x.runs for x in game.innings}
    found = (
        _loaded(plays, runs.get(half, 0), _outs_of(game, *half))
        for half, plays in halves_of(game).items()
    )
    return tuple(x for x in found if x)


def _outs_of(game: GameRecord, side: Side, inning: int) -> int:
    """その回のアウトの数。サヨナラの回は3つに届かないので、投手の記録から出す。"""
    last = max((x.inning for x in game.innings), default=0)
    if side is Side.HOME and inning == last and walked_off(game):
        pitched = sum(x.outs for x in game.pitching if x.side is side.other)
        return pitched - OUTS_PER_INNING * (inning - 1)
    return OUTS_PER_INNING


def walked_off(game: GameRecord) -> bool:
    """サヨナラで終わった試合か。9回からの裏にリードすると、その場で終わる。"""
    return any(
        x.side is Side.HOME and x.inning >= REGULATION and x.home > x.visitor
        for x in turns_of(game)
    )


def halves_of(game: GameRecord) -> Mapping[tuple[Side, int], tuple[PlateAppearance, ...]]:
    """攻撃の回ごとの打席。"""
    plays = sorted(game.plays, key=lambda x: (x.side, x.seq))
    return {half: tuple(x) for half, x in groupby(plays, key=lambda x: (x.side, x.inning))}


def _loaded(plays: tuple[PlateAppearance, ...], runs: int, outs: int) -> Loaded | None:
    """打席の結果だけで、アウトと得点の全部を説明できる回だけを見る。

    盗塁死や暴投の得点は打席の記録に出ない。混ざった回は、塁の人数を数え違えるので使わない。
    振り逃げは三振と見分けが付かず、盗塁死と同じ回に重なったときだけは、見逃す。
    """
    if sum(x.rbi for x in plays) != runs or _outs(plays) != outs:
        return None
    for count in range(BASES, len(plays)):
        before, after = plays[:count], plays[count:]
        # 出た打者は、アウトになったか、かえったか、塁にいるかのどれか
        if count - _outs(before) - sum(x.rbi for x in before) == BASES:
            return Loaded(
                side=plays[0].side,
                inning=plays[0].inning,
                outs=_outs(before),
                runs=sum(x.rbi for x in after),
                pitchers=tuple(dict.fromkeys(x.pitcher_id for x in after)),
            )
    return None


def _outs(plays: tuple[PlateAppearance, ...]) -> int:
    return sum(OUTS_MADE.get(x.kind, 0) for x in plays)


def turns_of(game: GameRecord) -> tuple[Turn, ...]:
    """先制、同点、勝ち越し、逆転の回を、進んだ順に。"""
    turns: list[Turn] = []
    score = {Side.HOME: 0, Side.VISITOR: 0}
    for half in sorted(game.innings, key=lambda x: (x.inning, x.side is Side.HOME)):
        before = score[half.side] - score[half.side.other]
        started = any(score.values())
        score[half.side] += half.runs
        what = _change(before, before + half.runs, started=started)
        if half.runs and what:
            turns.append(
                Turn(half.side, half.inning, half.runs, what, score[Side.HOME], score[Side.VISITOR])
            )
    return tuple(turns)


def _change(before: int, after: int, *, started: bool) -> str:
    """before と after は、攻めたチームから見た点差。"""
    if before > 0 or after < 0:
        return ""
    if after == 0:
        return "同点"
    if before < 0:
        return "逆転"
    return "勝ち越し" if started else "先制"


def player_names(game: GameRecord) -> Mapping[str, str]:
    """選手の番号から引く名前。"""
    names = {x.player_id: x.name for x in game.batting}
    return names | {x.player_id: x.name for x in game.pitching}


def moment_texts(game: GameRecord) -> Iterator[str]:
    """場面を、AI に渡す文にする。"""
    names = player_names(game)
    turns = turns_of(game)
    for x in turns:
        end = "、サヨナラ勝ち" if x is turns[-1] and walked_off(game) else ""
        yield (
            f"{_half(x.side, x.inning)}に{team_name(game, x.side)}が{x.runs}点を取って{x.what}{end}"
            f"。スコアは {x.home}-{x.visitor}"
        )
    yield from _deciding_text(game, names)
    for scene in loaded_of(game):
        outs = f"{scene.outs}死" if scene.outs else "無死"
        head = f"{team_name(game, scene.side)}は{_half(scene.side, scene.inning)}に{outs}満塁"
        pitchers = "、".join(names.get(x, "") for x in scene.pitchers)
        yield (
            f"{head}とし、そこから{scene.runs}点"
            if scene.runs
            else f"{head}としたが、そこからは無得点。抑えたのは{pitchers}"
        )


def deciding_play(game: GameRecord) -> PlateAppearance | None:
    """勝ったチームが、最後にリードを奪った打席。打席の記録だけで決まらなければ空。"""
    winner = leader(game.home_runs or 0, game.visitor_runs or 0)
    # 勝ち負けの付いた試合で最後に形が変わった回は、勝ったチームがリードを奪った回になる
    turns = turns_of(game)
    last = turns[-1] if turns else None
    if last is None or last.side is not winner:
        return None
    plays = halves_of(game).get((last.side, last.inning), ())
    if sum(x.rbi for x in plays) != last.runs:
        return None
    need = last.runs - abs(last.home - last.visitor) + 1
    return next(
        (play for count, play in enumerate(plays, 1) if sum(x.rbi for x in plays[:count]) >= need),
        None,
    )


def _deciding_text(game: GameRecord, names: Mapping[str, str]) -> Iterator[str]:
    play = deciding_play(game)
    if play:
        yield (
            f"決勝点は{_half(play.side, play.inning)}、{team_name(game, play.side)}の"
            f"{names.get(play.batter_id, '')}の{'サヨナラの' if walked_off(game) else ''}"
            f"{_WORDS.get(play.kind, '打席')}（打点{play.rbi}点）"
        )


def _half(side: Side, inning: int) -> str:
    return f"{inning}回{'裏' if side is Side.HOME else '表'}"


def team_name(game: GameRecord, side: Side) -> str:
    """そのチームの短い呼び名。"""
    return SHORT_NAMES[game.key.team_of(side)]
