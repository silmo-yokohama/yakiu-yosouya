# 仕様: PRC-preseason
# 設計: ARC-layers
"""開幕前の順位予想を、手で1回動かす。過去の年を同じ材料の形で試すのにも使う。

    python -m yakiu.jobs.preseason forecast 材料.json 去年.js 一昨年.js
    python -m yakiu.jobs.preseason trial 2023.json 2022.js 2021.js 2024.json 2023.js 2022.js ...

.js は、BASEMENT の年ごとの選手のファイル。材料は取得元の記録なので、リポジトリに入れない。
"""

import json
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date
from itertools import batched
from pathlib import Path
from random import Random

from yakiu.domain.preseason import Dice, TeamForecast, TeamMaterial, forecast, key_player_effect
from yakiu.domain.preseason_players import (
    FIELD,
    Player,
    SeasonWar,
    age_war,
    dh_gain,
    moves_war,
    projected_war,
)
from yakiu.domain.preseason_trial import PastLeague, compare
from yakiu.domain.teams import LEAGUE_OF, League
from yakiu.sources.basement import PlayerYear, read_players

# セ・リーグに DH がある最初の年
DH_FROM = 2027
# 割合の試し。足さない、半分、全部
SHARES = (0.0, 0.5, 1.0)
# 乱数の種。同じ材料なら、いつ動かしても同じ答えにする
SEED = 2027


@dataclass(frozen=True, slots=True)
class TeamInput:
    """NPB公式の記録から手で用意する、1球団ぶん。"""

    runs_for: int
    runs_against: int
    last_rank: int
    # 直近2年の二軍の勝敗
    farm: tuple[tuple[int, int], tuple[int, int]]
    openings: int | None


@dataclass(frozen=True, slots=True)
class PlayerInput:
    """翌年の支配下の選手、1人ぶん。"""

    player_id: str
    # 空なら、12球団を出た選手。途中で移ってから出た選手だけは、last_team と一緒に載せる
    next_team: str | None
    pitcher: bool
    # 前の年の主力でなければ、なくてもよい
    born: date | None
    newcomer: bool
    # 来日1年目の野手だけに要る、守れる位置
    positions: frozenset[str]
    available: float
    # 途中で移った選手だけに要る、前の年の最後の球団
    last_team: str | None


@dataclass(frozen=True, slots=True)
class KeyInput:
    player_id: str
    # 良い年を送ったときの WAR
    good_war: float


@dataclass(frozen=True, slots=True)
class Inputs:
    year: int
    teams: Mapping[str, TeamInput]
    players: Sequence[PlayerInput]
    key_players: Mapping[str, KeyInput]
    # 過去の年を試すときだけ。最後の順位の順と、引き分けを除いた勝率
    actual: Mapping[str, float]


class InputError(ValueError):
    """材料がそろっていないか、形が違う。"""


def read_inputs(text: str) -> Inputs:
    """手で用意した材料を読む。足りない列は、埋めずに止める。"""
    try:
        raw = json.loads(text)
        teams = {
            str(team): TeamInput(
                runs_for=int(each["runs_for"]),
                runs_against=int(each["runs_against"]),
                last_rank=int(each["last_rank"]),
                farm=(
                    (int(each["farm"][0][0]), int(each["farm"][0][1])),
                    (int(each["farm"][1][0]), int(each["farm"][1][1])),
                ),
                openings=None if each.get("openings") is None else int(each["openings"]),
            )
            for team, each in raw["teams"].items()
        }
        inputs = Inputs(
            year=int(raw["year"]),
            teams=teams,
            players=[
                PlayerInput(
                    player_id=str(each["id"]),
                    next_team=each["team"],
                    pitcher=bool(each["pitcher"]),
                    born=date.fromisoformat(each["born"]) if each.get("born") else None,
                    newcomer=bool(each.get("newcomer", False)),
                    positions=frozenset(each.get("positions", ())),
                    available=float(each.get("available", 1.0)),
                    last_team=each.get("last_team"),
                )
                for each in raw["players"]
            ],
            key_players={
                str(team): KeyInput(str(each["id"]), float(each["good_war"]))
                for team, each in raw.get("key_players", {}).items()
            },
            actual={str(team): float(rate) for team, rate in raw.get("actual", {}).items()},
        )
    except (KeyError, TypeError, IndexError, AttributeError) as error:
        message = f"材料の形が違う: {error!r}"
        raise InputError(message) from error
    if set(inputs.teams) != set(LEAGUE_OF):
        message = "材料に12球団がそろっていない"
        raise InputError(message)
    ids = [each.player_id for each in inputs.players]
    if len(ids) != len(set(ids)):
        message = "同じ選手が2回載っている"
        raise InputError(message)
    used = {team for each in inputs.players for team in (each.next_team, each.last_team) if team}
    unplaced = [
        each.player_id
        for each in inputs.players
        if (each.newcomer and not each.pitcher and not each.positions)
        or not each.positions <= set(FIELD)
    ]
    if unplaced:
        message = f"来日1年目の野手の守れる位置がないか、書き方が違う: {unplaced}"
        raise InputError(message)
    unknown = used - set(LEAGUE_OF)
    if unknown:
        message = f"知らない球団がある: {sorted(unknown)}"
        raise InputError(message)
    return inputs


def _season(rows: Sequence[PlayerYear]) -> SeasonWar | None:
    if not rows:
        return None
    return SeasonWar(
        offense=sum(row.offense for row in rows),
        defense=sum(row.defense for row in rows),
        pitching=sum(row.pitching for row in rows),
        appearances=sum(row.appearances for row in rows),
        innings=sum(row.innings for row in rows),
        positions=frozenset().union(*(row.positions for row in rows)),
    )


def _by_player(rows: Iterable[PlayerYear]) -> dict[str, list[PlayerYear]]:
    found: dict[str, list[PlayerYear]] = {}
    for row in rows:
        found.setdefault(row.player_id, []).append(row)
    return found


def build_players(
    inputs: Inputs, last: Iterable[PlayerYear], before: Iterable[PlayerYear]
) -> list[Player]:
    """翌年の選手の一覧に、BASEMENT の2年ぶんをつなぐ。一覧にいない去年の選手は、出た選手と見る。"""
    last_years, before_years = _by_player(last), _by_player(before)
    entered = {each.player_id: each for each in inputs.players}
    players = []
    for player_id in sorted(set(entered) | set(last_years)):
        entry = entered.get(player_id)
        rows = last_years.get(player_id, [])
        teams = {row.team for row in rows}
        last_team = entry.last_team if entry else None
        if last_team is None and len(teams) > 1:
            # 途中で移った選手は、どちらが最後か BASEMENT からは分からない
            if entry is None or entry.next_team is None or entry.next_team not in teams:
                message = f"{player_id} の前の年の最後の球団が要る"
                raise InputError(message)
            last_team = entry.next_team
        players.append(
            Player(
                player_id=player_id,
                # 一覧にいない選手は、投げた回の打者数の目安が打席より多ければ投手と見る
                pitcher=entry.pitcher
                if entry
                else 3 * sum(row.innings for row in rows) > sum(row.appearances for row in rows),
                born=entry.born if entry else None,
                last_team=last_team or next(iter(teams), None),
                next_team=entry.next_team if entry else None,
                last=_season(rows),
                before=_season(before_years.get(player_id, [])),
                newcomer=entry.newcomer if entry else False,
                positions=entry.positions if entry else frozenset(),
                available=entry.available if entry else 1.0,
            )
        )
    return players


def materials(inputs: Inputs, players: Sequence[Player], league: League) -> dict[str, TeamMaterial]:
    """1リーグぶんの材料。"""
    with_dh = league is League.CENTRAL and inputs.year >= DH_FROM
    return {
        team: TeamMaterial(
            runs_for=each.runs_for,
            runs_against=each.runs_against,
            moves=moves_war(players, team),
            age=age_war(players, team, inputs.year),
            dh=dh_gain(players, team) if with_dh else None,
            farm=(_rate(each.farm[0]), _rate(each.farm[1])),
        )
        for team, each in inputs.teams.items()
        if LEAGUE_OF[team] is league
    }


def _rate(record: tuple[int, int]) -> float:
    return record[0] / sum(record)


def run_forecast(
    inputs: Inputs, last: Sequence[PlayerYear], before: Sequence[PlayerYear], dice: Dice
) -> dict[str, object]:
    """12球団ぶんの数字。文はこのあとに書く。"""
    players = build_players(inputs, last, before)
    by_id = {each.player_id: each for each in players}
    leagues = []
    for league in League:
        teams = forecast(materials(inputs, players, league), dice)
        rows = [_row(inputs, by_id, teams, each, dice) for each in teams]
        leagues.append({"league": league.value, "teams": rows})
    names = {row.player_id: row.name for row in last}
    gone = [each.player_id for each in players if each.next_team is None]
    return {
        "leagues": leagues,
        # 載せ忘れが、そのまま「出た選手」になるので、人が見て確かめる
        "gone": [f"{player_id} {names.get(player_id, '')}" for player_id in gone],
    }


def _row(
    inputs: Inputs,
    players: Mapping[str, Player],
    league: Sequence[TeamForecast],
    each: TeamForecast,
    dice: Dice,
) -> dict[str, object]:
    key = inputs.key_players.get(each.team)
    effect = None
    if key:
        player = players.get(key.player_id)
        if player is None or player.next_team != each.team:
            message = f"{each.team} のキーマンが、その球団にいない"
            raise InputError(message)
        added = key.good_war - projected_war(player) * player.available
        effect = asdict(key_player_effect(league, each.team, added, dice))
    return {
        "team": each.team,
        "wins": each.wins,
        "losses": each.losses,
        "lastRank": inputs.teams[each.team].last_rank,
        "finish": list(each.finish),
        "factors": asdict(each.factors),
        "openings": inputs.teams[each.team].openings,
        "keyPlayerEffect": effect,
    }


def past_leagues(
    inputs: Inputs, last: Sequence[PlayerYear], before: Sequence[PlayerYear]
) -> list[PastLeague]:
    """過去の1年を、結果と組にする。順位は勝率の順。"""
    if set(inputs.actual) != set(LEAGUE_OF):
        message = f"{inputs.year}年の結果に12球団がそろっていない"
        raise InputError(message)
    players = build_players(inputs, last, before)
    found = []
    for league in League:
        rates = {team: rate for team, rate in inputs.actual.items() if LEAGUE_OF[team] is league}
        found.append(
            PastLeague(
                year=inputs.year,
                materials=materials(inputs, players, league),
                actual=sorted(rates, key=lambda team: -rates[team]),
                rates=rates,
            )
        )
    return found


def run_trial(
    years: Iterable[tuple[Inputs, Sequence[PlayerYear], Sequence[PlayerYear]]],
) -> list[dict[str, object]]:
    """出入りと年齢を、足さない、半分、全部で試した、当たり具合の表。"""
    past = [league for year in years for league in past_leagues(*year)]
    return [
        {"moves": moves, "age": age, **asdict(result)}
        for (moves, age), result in compare(past, SHARES).items()
    ]


def _load(paths: Sequence[str]) -> tuple[Inputs, Sequence[PlayerYear], Sequence[PlayerYear]]:
    texts = [Path(path).read_text(encoding="utf-8") for path in paths]
    return read_inputs(texts[0]), read_players(texts[1]), read_players(texts[2])


def main(arguments: Sequence[str]) -> int:
    command, *paths = arguments or [""]
    if command not in ("forecast", "trial") or not paths or len(paths) % 3:
        sys.stderr.write(f"{__doc__}\n")
        return 2
    years = [_load(group) for group in batched(paths, 3, strict=True)]
    dice = Random(SEED)  # noqa: S311 秘密には使わない
    result = run_forecast(*years[0], dice) if command == "forecast" else run_trial(years)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
