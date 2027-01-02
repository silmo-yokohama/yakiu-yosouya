# 仕様: PRC-materials
# 設計: DAT-awards
"""選手の表彰歴から、文章の話に使う短い文を作る。"""

from collections.abc import Iterable
from dataclasses import dataclass

# 1人に並べる賞の数。多いと、ほかの材料が埋もれる
SHOWN_AWARDS = 4


@dataclass(frozen=True, slots=True)
class Award:
    """1人の選手が、1年に受けた1つの賞。"""

    season: int
    player_id: str
    title: str
    # 「打率 .333、2年連続2度目」の形。添え書きがなければ空の文字
    details: str = ""
    # その年のページの、上からの番号。大きい賞ほど上にある
    place: int = 0


def awards_text(awards: Iterable[Award], season: int, player_id: str) -> str | None:
    """season より前に受けた賞を、新しい年から並べる。なければ空。"""
    found = [x for x in awards if x.season < season and x.player_id == player_id]
    newest = sorted(found, key=lambda x: (-x.season, x.place))[:SHOWN_AWARDS]
    return "、".join(_one(x) for x in newest) or None


def _one(award: Award) -> str:
    details = f"（{award.details}）" if award.details else ""
    return f"{award.season}年 {award.title}{details}"
