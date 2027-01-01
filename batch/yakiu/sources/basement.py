# 仕様: PRC-materials, PRC-preseason
# 設計: ARC-services
"""BASEMENT の、選手の1年ぶんの指標を読む。

選手の一覧は、年ごとの JavaScript のファイルに入っている。ファイルの名前は更新のたびに変わるので、
トップページから本体のファイル、本体のファイルから年のファイルへと、住所をたどる。
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass

from yakiu.domain.preseason_players import FIELD
from yakiu.sources.page import PageError

INDEX_PATH = "/"
ASSETS = "/assets/"
# BASEMENT の1文字の球団名から、球団の記号を引く
TEAM_MARKS: Mapping[str, str] = {
    "神": "t",
    "巨": "g",
    "デ": "db",
    "広": "c",
    "ヤ": "s",
    "中": "d",
    "ソ": "h",
    "西": "l",
    "日": "f",
    "オ": "b",
    "ロ": "m",
    "楽": "e",
}
# 守備の行に出るが、守る位置として数えないもの
NOT_FIELD = frozenset({"DH", "P"})
# WAR の合計と内訳の和の、丸めでずれてよい幅
ROUNDING = 0.05


@dataclass(frozen=True, slots=True)
class PlayerYear:
    """1人の、1球団での1年ぶん。途中で移った選手は、球団ごとに1つずつある。"""

    player_id: str
    name: str
    team: str
    war: float
    # 打撃と走塁、守備、投球の WAR。足すと war になる
    offense: float
    defense: float
    pitching: float
    # 打席の数と、投げた回。0.1 は1回の3分の1ではなく、10分の1の小数
    appearances: int
    innings: float
    # リーグの平均を100とした FIP。投げていなければ空
    fip_minus: float | None
    # 守った位置。例: 1B、CF
    positions: frozenset[str]


def read_bundle_path(html: str) -> str:
    """トップページから、本体のファイルの住所を読む。"""
    return ASSETS + _only(r'src="/assets/(index-[\w-]+\.js)"', html, "本体のファイル")


def read_players_path(bundle: str, year: int) -> str:
    """本体のファイルから、その年の一軍の選手のファイルの住所を読む。"""
    return ASSETS + _only(rf"\./({year}_1g-[\w-]+\.js)", bundle, f"{year}年の選手のファイル")


def _only(pattern: str, text: str, what: str) -> str:
    found = set(re.findall(pattern, text))
    if len(found) != 1:
        message = f"{what}が1つのはずが{len(found)}個ある"
        raise PageError(message)
    return str(found.pop())


def read_players(script: str) -> tuple[PlayerYear, ...]:
    """年のファイルから、選手を読む。"""
    found = re.search(r"JSON\.parse\(`(.*)`\)", script, re.DOTALL)
    if not found:
        message = "選手のファイルの形が違う"
        raise PageError(message)
    # JavaScript の文字の中で、逆斜線を付けて書かれた記号を戻す
    text = re.sub(r"\\([\\`$])", r"\1", found[1])
    try:
        rows: object = json.loads(text)
    except ValueError as error:
        message = "選手のファイルが JSON として読めない"
        raise PageError(message) from error
    if not isinstance(rows, list) or not rows:
        message = "選手が1人もいない"
        raise PageError(message)
    return tuple(_player(row) for row in rows)


def _player(row: object) -> PlayerYear:
    record = _table(row, "選手")
    player_id = str(record.get("playerID") or "")
    mark = str(record.get("team"))
    if not player_id or mark not in TEAM_MARKS:
        message = f"選手の番号か球団の形が違う: {player_id} {mark}"
        raise PageError(message)
    stats = _table(record.get("Stats"), player_id)
    war = _table(stats.get("war"), player_id)
    bat = _table(stats.get("bat") or {}, player_id)
    pitched = _table(_table(stats.get("pit") or {}, player_id).get("total") or {}, player_id)
    fielding = stats.get("fld") or []
    if not isinstance(fielding, list):
        message = f"{player_id} の守備の形が違う"
        raise PageError(message)
    total = _number(war, "WAR", player_id)
    if total is None:
        message = f"{player_id} の WAR がない"
        raise PageError(message)
    offense = (_number(war, "batWAR", player_id) or 0.0) + (
        _number(war, "runnWAR", player_id) or 0.0
    )
    defense = _number(war, "fldWAR", player_id) or 0.0
    pitching = _number(war, "pitWAR", player_id) or 0.0
    # 投手の打つ分のように、もともと空の列がある。あるはずの列が空かどうかは、合計と照らして見分ける
    if abs(total - offense - defense - pitching) > ROUNDING:
        message = f"{player_id} の WAR の内訳が、合計と合わない"
        raise PageError(message)
    places = {str(_table(each, player_id).get("POS")) for each in fielding} - NOT_FIELD
    if not places <= set(FIELD):
        message = f"{player_id} に知らない守備の位置がある: {sorted(places - set(FIELD))}"
        raise PageError(message)
    return PlayerYear(
        player_id=player_id,
        name=str(record.get("nameJ") or record.get("nameSponavi") or ""),
        team=TEAM_MARKS[mark],
        war=total,
        offense=offense,
        defense=defense,
        pitching=pitching,
        appearances=int(_number(bat, "PA", player_id) or 0),
        innings=_number(pitched, "IP", player_id) or 0.0,
        fip_minus=_number(pitched, "FIP-", player_id),
        positions=frozenset(places),
    )


def _table(value: object, what: str) -> dict[str, object]:
    if not isinstance(value, dict):
        message = f"{what} の形が違う"
        raise PageError(message)
    return {str(key): each for key, each in value.items()}


def _number(table: Mapping[str, object], key: str, what: str) -> float | None:
    """数字か空。列そのものがないときは、形が変わったと見て止める。空の表は、出ていない選手。"""
    if not table:
        return None
    if key not in table:
        message = f"{what} に {key} の列がない"
        raise PageError(message)
    value = table[key]
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        message = f"{what} の {key} が数字ではない"
        raise PageError(message)
    return float(value)
