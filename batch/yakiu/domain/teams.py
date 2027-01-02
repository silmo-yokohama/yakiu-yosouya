# 仕様: PRC-standings, PRC-estimate, PRC-materials
# 設計: DAT-games, DAT-careers
"""球団の記号と名前、リーグ。記号は NPB公式の住所で使われている英小文字。"""

from collections.abc import Mapping
from enum import StrEnum

# 取得元のページに出る正式名から、記号を引く
TEAMS: Mapping[str, str] = {
    "阪神タイガース": "t",
    "読売ジャイアンツ": "g",
    "横浜DeNAベイスターズ": "db",
    "広島東洋カープ": "c",
    "東京ヤクルトスワローズ": "s",
    "中日ドラゴンズ": "d",
    "福岡ソフトバンクホークス": "h",
    "埼玉西武ライオンズ": "l",
    "北海道日本ハムファイターズ": "f",
    "オリックス・バファローズ": "b",
    "千葉ロッテマリーンズ": "m",
    "東北楽天ゴールデンイーグルス": "e",
}

# 文に書く、短い呼び名
SHORT_NAMES: Mapping[str, str] = {
    "t": "阪神",
    "g": "巨人",
    "db": "DeNA",
    "c": "広島",
    "s": "ヤクルト",
    "d": "中日",
    "h": "ソフトバンク",
    "l": "西武",
    "f": "日本ハム",
    "b": "オリックス",
    "m": "ロッテ",
    "e": "楽天",
}


def team_of_club(club: str) -> str | None:
    """選手の経歴に出る球団の書き方（「千葉ロッテ」など）から、記号を引く。

    「横浜」のような前の名前は、いまの球団とみる。いまの12球団にないか、1つに決まらなければ空。
    """
    found = [team for name, team in TEAMS.items() if club and club in name]
    return found[0] if len(found) == 1 else None


class League(StrEnum):
    """どちらのリーグか。"""

    CENTRAL = "central"
    PACIFIC = "pacific"


# 文に書く、リーグの呼び名
LEAGUE_NAMES: Mapping[League, str] = {
    League.CENTRAL: "セ・リーグ",
    League.PACIFIC: "パ・リーグ",
}

LEAGUE_OF: Mapping[str, League] = {
    **dict.fromkeys(("t", "g", "db", "c", "s", "d"), League.CENTRAL),
    **dict.fromkeys(("h", "l", "f", "b", "m", "e"), League.PACIFIC),
}
