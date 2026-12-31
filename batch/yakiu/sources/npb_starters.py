# 仕様: PRC-materials, PRC-trouble
# 設計: DAT-starters
"""NPB公式の「予告先発」のページを読む。

試合のある日の中身は、オフの間は見られない。ページで使っているスタイルの名前と、
試合のない日のページから形を決めてある（docs/roadmap.md の「確かめること」）。
違っていたときに誤った先発を残さないよう、少しでも外れたら失敗する。
"""

from collections.abc import Mapping, Sequence
from datetime import date

from yakiu.domain.game import ScheduledGame, Side, Starter
from yakiu.domain.teams import TEAMS
from yakiu.sources.npb_paths import read_game_path
from yakiu.sources.page import Node, PageError, parse, player_id

STARTERS_PATH = "/announcement/starter/"
# 名前の代わりに出そうな言葉。まだ発表がないものとして扱う
PENDING = {"未定", "未発表", "発表待ち", "調整中", "-", "－"}
NO_GAMES = "試合が予定されていません。"


def _side(unit: Node, where: str, teams: Mapping[str, str]) -> tuple[str, str, str | None]:
    boxes = [*unit.find_all(class_=f"team_{where}"), *unit.find_all(class_=f"team_{where}2")]
    if len(boxes) != 1:
        message = "予告先発の、チームの欄の形が違う"
        raise PageError(message)
    team = teams.get("".join(boxes[0].one("img").attrs.get("alt", "").split()))
    if not team:
        message = "予告先発に、知らない球団がある"
        raise PageError(message)
    name = boxes[0].one("span").text()
    name = "" if name in PENDING else name
    number = player_id(boxes[0]) if boxes[0].find_all("a") else None
    return team, name, number


def _game(unit: Node, pair: set[str], games: Sequence[ScheduledGame]) -> ScheduledGame:
    found = [game for game in games if {game.key.home, game.key.visitor} == pair]
    if len(found) > 1:
        # ダブルヘッダーは、試合の住所の回戦で見分ける
        keys = [read_game_path(link.attrs.get("href", "")) for link in unit.find_all("a")]
        found = [game for game in found if game.key in keys]
    if len(found) != 1:
        message = "予告先発の試合を、日程の1試合に決められない"
        raise PageError(message)
    return found[0]


def read_starters(
    html: str, day: date, games: Sequence[ScheduledGame], *, teams: Mapping[str, str] = TEAMS
) -> tuple[Starter, ...]:
    """その日の予告先発を読む。名前がまだ出ていないチームは入れない。"""
    page = parse(html)
    if not any(
        node.tight() == f"{day.month}月{day.day}日の予告先発投手" for node in page.find_all("h4")
    ):
        message = f"{day.isoformat()} の予告先発ではない"
        raise PageError(message)
    units = page.find_all(class_="unit")
    units = [unit for unit in units if unit.find_all("span") and "menu" not in unit.attrs["class"]]
    if not units:
        if NO_GAMES in page.one("div", class_="contents").tight() and not games:
            return ()
        message = "予告先発の中身がない"
        raise PageError(message)
    starters: list[Starter] = []
    for unit in units:
        sides = [_side(unit, where, teams) for where in ("left", "right")]
        game = _game(unit, {team for team, _, _ in sides}, games)
        starters += [
            Starter(
                game_id=game.key.game_id,
                side=Side.HOME if team == game.key.home else Side.VISITOR,
                name=name,
                player_id=number,
            )
            for team, name, number in sides
            if name
        ]
    if len({(x.game_id, x.side) for x in starters}) != len(starters):
        message = "同じ試合の予告先発が2つある"
        raise PageError(message)
    return tuple(starters)
