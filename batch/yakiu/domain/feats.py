# 仕様: PRC-results
"""1試合の中の、珍しい記録と達成が難しい記録を見つける。

1球ごとの中身とトリプルプレーは、いまの記録からは分からないので入れない。
"""

from collections.abc import Iterator, Sequence

from yakiu.domain.game import (
    HITS,
    OUTS_PER_INNING,
    GameRecord,
    Kind,
    PitchingLine,
    PlateAppearance,
    Side,
    Status,
)
from yakiu.domain.moments import OUTS_MADE

GRAND_SLAM = 4
# 記録の材料の、名前のあとに付ける言葉。AI への頼みごとも、この言葉で記録を見分ける
FEAT_LABEL = "の記録: "
# 猛打賞の安打の数
PRIZE_HITS = 3
MANY_HOME_RUNS = 2
MANY_STRIKEOUTS = 10
# ハイクオリティスタート。7回以上を、自責点2以内
HQS_OUTS = 7 * OUTS_PER_INNING
HQS_EARNED = 2
# これより少ない球数の完封を、マダックスと呼ぶ
FEW_PITCHES = 100


def home_run_word(play: PlateAppearance) -> str:
    """本塁打の呼び方。"""
    first = "先頭打者" if play.seq == 1 else ""
    return f"{first}{'満塁' if play.rbi == GRAND_SLAM else ''}本塁打"


def batter_kinds(game: GameRecord, side: Side, player_id: str) -> list[Kind]:
    """打者1人の、打席の結果の全部。"""
    return [x.kind for x in game.plays if x.side is side and x.batter_id == player_id]


def hit_count(kinds: Sequence[Kind]) -> int:
    """打席の結果のうち、安打の数。"""
    return sum(x in HITS for x in kinds)


def batting_feats(kinds: Sequence[Kind]) -> Iterator[str]:
    """打者1人の記録。kinds は、その試合の打席の結果の全部。"""
    if hit_count(kinds) >= PRIZE_HITS:
        yield "猛打賞"
    if kinds.count(Kind.HOME_RUN) >= MANY_HOME_RUNS:
        yield f"1試合{kinds.count(Kind.HOME_RUN)}本塁打"
    if set(kinds) >= HITS:
        yield "サイクル安打"


def pitching_feats(game: GameRecord, line: PitchingLine) -> Iterator[str]:
    """投手1人の記録。"""
    staff = [x for x in game.pitching if x.side is line.side]
    if len(staff) == 1 and game.status is Status.FINAL:
        yield _complete(game, line)
        if _shut_out(game, line) and 0 < line.pitches < FEW_PITCHES:
            yield f"マダックス（{line.pitches}球の完封）"
    if line.line_no == 1 and line.outs >= HQS_OUTS and line.earned_runs <= HQS_EARNED:
        yield "ハイクオリティスタート（HQS）"
    if line.strikeouts >= MANY_STRIKEOUTS:
        yield "2桁奪三振"


def _shut_out(game: GameRecord, line: PitchingLine) -> bool:
    """完封か。0-0の引き分けは入れない。"""
    return not game.runs_of(line.side.other) and bool(game.runs_of(line.side))


def _complete(game: GameRecord, line: PitchingLine) -> str:
    """1人で投げ切った試合の呼び方。"""
    if not _shut_out(game, line):
        return "完投"
    if line.hits:
        return "完封"
    faced = [x for x in game.plays if x.side is line.side.other]
    perfect = line.batters == line.outs and all(OUTS_MADE.get(x.kind) == 1 for x in faced)
    return "完全試合" if perfect else "ノーヒットノーラン"
