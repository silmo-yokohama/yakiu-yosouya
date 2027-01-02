# 仕様: SCR-top, SCR-game, PRC-stop
# 設計: ARC-pages, DAT-predictions, DAT-reviews, DAT-comments, DAT-switches
"""残した予想と結果を、ページの組み立てが読む JSON にする。形は src/domain/site.ts とそろえる。"""

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from yakiu.domain.estimate import Material
from yakiu.domain.game import GameRecord, ScheduledGame, Side
from yakiu.domain.materials import PART_NAMES, is_counted
from yakiu.domain.scoring import Score, lineup_hits, score_of
from yakiu.domain.source import Source
from yakiu.domain.standings import results_of, savings_line, standings
from yakiu.domain.teams import League
from yakiu.store.writings import Stored

_JAPAN = ZoneInfo("Asia/Tokyo")
# 答え合わせの言葉に使う、中盤までの回（SCR-game）
_SEVENTH = 7
_NPB = [Source.NPB.value]

type Json = Mapping[str, object]


@dataclass(frozen=True, slots=True)
class _Words:
    """材料の行に出す、決まった言葉。"""

    method: str
    # 元の数字を言葉にした材料がないときに出す
    lead: str = ""
    sources: Sequence[Source] = (Source.NPB,)


_IN_SCORE = {
    Material.TEAM: _Words(
        "今季の平均得点、平均失点とリーグ平均の差を、半分だけ信じて足す",
        "リーグの平均得点に、両チームの打線と守りの力を足し引きした数字",
    ),
    Material.STARTER: _Words(
        "先発の力をリーグ平均と比べ、投げそうな回のぶんだけ、相手の得点を増減する"
    ),
    Material.PARK: _Words(
        "ホームの差はどの試合も同じ。球場の点の入りやすさは両方に掛ける",
        "ホームのチームに差を付け、球場の点の入りやすさを足し引きする",
    ),
    Material.ABSENCE: _Words(
        "休む選手と代わりに出る選手の、1試合あたりの WAR の差を、点に直して半分だけ信じる",
        "休む選手の代わりに出る選手との、力の差のぶんを足し引きする",
        (Source.NPB, Source.BASEMENT),
    ),
}
# 理由にだけ使う材料の呼び名。並べる順でもある
_REFERENCE = {
    Material.MATCHUP: "今季の対戦",
    Material.FORM: "最近の勢い",
    Material.BULLPEN: "救援の疲れ",
    Material.JINX: "ジンクス",
}
_NOT_IN_SCORE = _Words("点数に入れない")
_LABELS = PART_NAMES | _REFERENCE


@dataclass(frozen=True, slots=True)
class Season:
    year: int
    opening_day: date
    # 公式戦の最後の日。まだ決まらないうちは空
    finished_on: date | None = None


@dataclass(frozen=True, slots=True)
class Comment:
    """順位表の一言と、書いた日。"""

    text: str
    written_on: date


def minute_text(at: datetime) -> str:
    """日本の時刻を、分まで。"""
    return at.astimezone(_JAPAN).strftime("%Y-%m-%dT%H:%M")


def _pair(home: object, visitor: object) -> Json:
    return {"home": home, "visitor": visitor}


def _camel(value: object) -> object:
    """項目の名前を、画面の側の書き方（atBats）に直す。"""
    if isinstance(value, list):
        return [_camel(x) for x in value]
    if not isinstance(value, dict):
        return value
    return {
        head + "".join(x.title() for x in rest): _camel(x)
        for name, x in value.items()
        for head, *rest in [str(name).split("_")]
    }


def prediction_of(published_at: datetime, text: str) -> Json:
    """1試合の予想。text は、残したときの JSON。"""
    body = json.loads(text)
    written = body["written"]
    parts = {x["material"]: x for x in body["parts"]}
    return {
        "publishedAt": minute_text(published_at),
        "score": written["pick"]["score"] if written else None,
        "chance": body["chance"],
        "expected": _pair(
            *(body["base"] + sum(x[side] for x in parts.values()) for side in ("home", "visitor"))
        ),
        "odds": [{"score": score, "percent": percent} for score, percent in body["top_scores"]],
        "bigMargin": round(body["big_margin"]),
        "ownOdds": body["own_odds"],
        "reversedBy": [_LABELS[x] for x in written["pick"]["used"]] if written else [],
        "swing": written["why"] if written else None,
        "includesLastSeason": body["includes_last_season"],
        "materials": [
            *_scored(body["base"], parts, body["facts"], _lineup(body["batters"])),
            *_reference(body["facts"]),
        ],
        # absent を足す前に残した予想には、この項目がない
        "absences": list(_absences(body.get("absent", {}))),
        # BASEMENT の指標は、まだ取り込んでいない
        "sabermetrics": None,
        "writing": _camel(_prediction_writing(written["writing"])) if written else None,
    }


def _lineup(batters: Mapping[str, Sequence[Mapping[str, object]]]) -> object:
    # 打者の左右は、取り込んだページに載っていない
    return _camel({side: [{**x, "hand": None} for x in rows] for side, rows in batters.items()})


def _absences(absent: Mapping[str, Sequence[Mapping[str, object]]]) -> Iterable[Json]:
    """抜けた選手と、報道で分かった理由。"""
    for side, moves in absent.items():
        for move in moves:
            yield {
                "side": side,
                "name": move["name"],
                "position": move["position"],
                "removedOn": move["move_date"],
                "reason": move["reason"] or None,
                "links": move["links"],
                "sources": _NPB,
            }


def _leads(facts: Iterable[Mapping[str, object]], material: Material) -> str:
    return "\n".join(str(x["text"]) for x in facts if x["material"] == material)


def _material(
    label: str, words: _Words, lead: str, runs: Json, lineup: object = None, **kind: object
) -> Json:
    return {
        "label": label,
        **kind,
        "runs": runs,
        "lead": lead or words.lead,
        "rows": [],
        "lineup": lineup,
        "method": words.method,
        "sources": [x.value for x in words.sources],
    }


def _scored(
    base: float,
    parts: Mapping[str, Mapping[str, float]],
    facts: Sequence[Mapping[str, object]],
    lineup: object,
) -> Iterable[Json]:
    """点数に入れた材料。最初の行に、リーグの平均得点を含める。"""
    for material, words in _IN_SCORE.items():
        first, part = material is Material.TEAM, parts[material]
        if not is_counted(material, part["home"], part["visitor"]):
            continue
        start = base if first else 0
        yield _material(
            PART_NAMES[material],
            words,
            _leads(facts, material),
            _pair(start + part["home"], start + part["visitor"]),
            lineup if material is Material.STARTER else None,
            kind="base" if first else "adjust",
            inScore=True,
        )


def _reference(facts: Sequence[Mapping[str, object]]) -> Iterable[Json]:
    """理由にだけ使った材料。"""
    for material, label in _REFERENCE.items():
        lead = _leads(facts, material)
        if lead:
            yield _material(label, _NOT_IN_SCORE, lead, _pair(0, 0), kind="adjust", inScore=False)


def _prediction_writing(writing: Mapping[str, object]) -> Json:
    """理屈の名前のような、画面に出さない項目は外す。"""
    names = ("teaser", "say", "reasons", "sections", "closing", "risk")
    # stories を足す前に残した予想には、この項目がない
    stories = writing.get("stories", [])
    return {**{x: writing[x] for x in names}, "stories": stories, "fans": _fans(writing)}


def _fans(writing: Mapping[str, object]) -> Json:
    return _pair(writing["fan_home"], writing["fan_visitor"])


def result_of(game: GameRecord, stored: Stored, at: datetime) -> Json | None:
    """1試合の結果と答え合わせ。at は結果を取り込んだ時刻で、答え合わせの文がないときに使う。"""
    score = score_of(game)
    if score is None:
        return None
    writing = json.loads(stored.review) if stored.review else None
    predicted = json.loads(stored.prediction)["lineups"]
    return {
        "updatedAt": minute_text(stored.reviewed_at or at),
        "score": asdict(score),
        "afterSeventh": _after_seventh(game),
        "lineupHits": _pair(
            *(
                lineup_hits({x["player_id"] for x in predicted[side]}, game, side)
                for side in (Side.HOME, Side.VISITOR)
            )
        ),
        "writing": writing
        and {
            **{x: writing[x] for x in ("headline", "points", "body")},
            # 項目を足す前に残した答え合わせにはない
            "extra": writing.get("extra"),
            "fans": _fans(writing),
        },
    }


def _after_seventh(game: GameRecord) -> Json | None:
    """7回を終えたときの得点。7回まで進まなかった試合は空。"""
    if max((x.inning for x in game.innings), default=0) < _SEVENTH:
        return None
    runs = {
        side: sum(x.runs for x in game.innings if x.side is side and x.inning <= _SEVENTH)
        for side in Side
    }
    return asdict(Score(runs[Side.HOME], runs[Side.VISITOR]))


def game_of(row: ScheduledGame, stored: Stored, result: GameRecord | None, at: datetime) -> Json:
    names = {x["side"]: x["name"] for x in json.loads(stored.prediction)["starters"]}
    return {
        "id": row.key.game_id,
        "date": row.key.game_date.isoformat(),
        "startsAt": row.start_time,
        "park": row.place,
        "home": row.key.home,
        "visitor": row.key.visitor,
        "status": result.status.value if result else "scheduled",
        "starters": _pair(names.get(Side.HOME), names.get(Side.VISITOR)),
        "prediction": prediction_of(stored.predicted_at, stored.prediction),
        "result": result_of(result, stored, at) if result else None,
    }


def standings_of(
    games: Iterable[GameRecord],
    last_orders: Mapping[League, Sequence[str]],
    comments: Mapping[League, Comment],
    through: date,
) -> Json:
    """through の日までに終わった試合の順位表。"""
    results = results_of(games)
    return {
        "through": through.isoformat(),
        "sources": _NPB,
        "leagues": [
            {
                "league": league.value,
                "rows": [
                    {
                        "team": x.team,
                        "wins": x.wins,
                        "losses": x.losses,
                        "draws": x.draws,
                        "gap": float(x.gap),
                        "recent": [y.value for y in x.recent],
                    }
                    for x in standings(results, last_orders[league], league)
                ],
                "comment": _comment(comments.get(league)),
                "savings": [
                    {
                        "team": team,
                        "points": [
                            {"date": day.isoformat(), "value": value}
                            for day, value in savings_line(results.get(team, ()))
                        ],
                    }
                    for team in last_orders[league]
                ],
            }
            for league in League
        ],
    }


def _comment(one: Comment | None) -> Json | None:
    if one is None:
        return None
    return {"text": one.text, "sources": _NPB, "writtenOn": one.written_on.isoformat()}


def site_text(  # noqa: PLR0913 画面の1枚ぶんを、名前つきで渡すため
    *,
    notice: str | None,
    today: date,
    season: Season,
    games: Sequence[Json],
    table: Json,
    switches: Mapping[Source, bool],
) -> str:
    """組み立てに渡す JSON。取得元のスイッチは、組み立ての側で当てる（PRC-stop）。"""
    site = {
        "notice": notice,
        "today": today.isoformat(),
        "season": {
            "year": season.year,
            "openingDay": season.opening_day.isoformat(),
            "finishedOn": season.finished_on and season.finished_on.isoformat(),
        },
        "games": games,
        "standings": table,
        # 順位予想は、まだ書き出していない（T9）
        "preseason": None,
    }
    return json.dumps(
        {"site": site, "switches": {x.value: y for x, y in switches.items()}}, ensure_ascii=False
    )
