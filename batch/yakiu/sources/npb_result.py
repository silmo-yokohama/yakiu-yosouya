# 設計: DAT-plays
"""NPB公式の打撃成績の表に出る、打席の結果の書き方。

ここにない書き方は推測で読まない。その試合だけを残さずに、足りない言葉を知らせる。
"""

import re

from yakiu.domain.game import Kind
from yakiu.domain.pairing import UnknownResultError

# 打球の方向。左中と右中は間、線は線ぎわ
_WHERE = "左中|右中|左線|右線|投|捕|一|二|三|遊|左|中|右"
# 方向のあとに続く言葉
_BATTED = {
    "安": Kind.SINGLE,
    "前安": Kind.SINGLE,
    "越安": Kind.SINGLE,
    "バ安": Kind.SINGLE,
    "２": Kind.DOUBLE,
    "越２": Kind.DOUBLE,
    "３": Kind.TRIPLE,
    "越３": Kind.TRIPLE,
    "本": Kind.HOME_RUN,
    "越本": Kind.HOME_RUN,
    "ゴロ": Kind.GROUND_OUT,
    "飛": Kind.FLY_OUT,
    "邪飛": Kind.FLY_OUT,
    "直": Kind.LINE_OUT,
    "邪直": Kind.LINE_OUT,
    "併打": Kind.DOUBLE_PLAY,
    "ゴ失": Kind.ERROR,
    "飛失": Kind.ERROR,
    "野選": Kind.FIELDERS_CHOICE,
    "犠打": Kind.SAC_BUNT,
    "犠失": Kind.SAC_BUNT_ERROR,
    "犠野": Kind.SAC_BUNT_CHOICE,
    "犠飛": Kind.SAC_FLY,
}
# 方向のない言葉。「三振」は三塁の方向ではないので、先に見る
_WHOLE = {
    "三振": Kind.STRIKEOUT,
    # 振り逃げ。塁に出ても、打者にも投手にも三振が付く
    "振逃": Kind.STRIKEOUT,
    "四球": Kind.WALK,
    "敬遠四": Kind.INTENTIONAL_WALK,
    "死球": Kind.HIT_BY_PITCH,
}
_RBI = {"": 0, "①": 1, "②": 2, "③": 3, "④": 4}
_CELL = re.compile(rf"(?P<where>{_WHERE})(?P<how>.+)")


def read_result(text: str) -> tuple[Kind, str, int]:
    """「中前安①」を、結果、方向、打点に分ける。"""
    body = text.rstrip("①②③④")
    rbi = _RBI.get(text[len(body) :])
    if rbi is not None and body in _WHOLE:
        return _WHOLE[body], "", rbi
    found = _CELL.fullmatch(body)
    if rbi is None or not found or found["how"] not in _BATTED:
        raise UnknownResultError(text[:10])
    return _BATTED[found["how"]], found["where"], rbi
