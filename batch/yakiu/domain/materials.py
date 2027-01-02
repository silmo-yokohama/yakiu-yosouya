# 仕様: PRC-materials, PRC-notes, PRC-pick, PRC-estimate
"""前の日までの記録から、1試合ぶんの判断材料を、数字の入った短い文と図にまとめる。

AI に計算させないため、文に出す数字は全部ここで出す。数字の後ろには、必ず言葉を付ける。
"""

from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date

from yakiu.domain.awards import Award, awards_text
from yakiu.domain.careers import Career, years_at
from yakiu.domain.duels import Ledger, duel_text, ground_text, meeting_text, standing
from yakiu.domain.estimate import Material
from yakiu.domain.forecast import Forecast
from yakiu.domain.game import (
    HITS,
    NOT_AT_BAT,
    OUTS_PER_INNING,
    DayPlan,
    Decision,
    GameRecord,
    Kind,
    MoveKind,
    Outing,
    PitchingLine,
    RosterMove,
    Side,
    Starter,
    last_year,
    leader,
)
from yakiu.domain.lineup import Batter, still_out
from yakiu.domain.notes import Story
from yakiu.domain.scoring import Score, score_of
from yakiu.domain.season import COUNTED
from yakiu.domain.source import Source
from yakiu.domain.teams import SHORT_NAMES
from yakiu.domain.writing import Fact, Figure, HitRow, Hits, RecordRow, Records

NPB = frozenset({Source.NPB})
# 直近と呼ぶ試合の数（PRC-materials）
STARTER_GAMES = 3
HOT_GAMES = 5
BULLPEN_GAMES = 5
FORM_GAMES = 10
# これより少ない打数や試合からは、調子やジンクスを言わない。1本、1勝で大きく振れるため
HOT_AT_BATS = 10
FACED_AT_BATS = 5
# その相手に1回投げただけでは、相性とは言わない
VERSUS_OUTINGS = 2
# ここまでの登板では、得意とも苦手とも言い切らない（PRC-writing）
VERSUS_THIN = 3
# 朝に調べた因縁の材料の書き出し。AI に見分けさせるので、指示文でも使う
STORY_LABEL = "因縁: "
JINX_GAMES = 5
SHOWN_BATTERS = 3
# 公示を材料に載せる日数
MOVE_DAYS = 7
# 両チームの差がこれより小さい材料は、互角とする（SCR-game）
EVEN_RUNS = 0.03
WEEKDAYS = "月火水木金土日"
INNINGS_FOR_ERA = 9

# 点数に入れる材料の呼び名（PRC-estimate）。AI に渡す文にも、画面にも、この名前で出す
PART_NAMES = {
    Material.TEAM: "チームの力",
    Material.STARTER: "先発と相手打線",
    Material.PARK: "球場とホーム",
    Material.ABSENCE: "欠場と代わりの選手",
}


def is_counted(material: Material, home: float, visitor: float) -> bool:
    """休む選手の分をまだ計算していなければ偽。「互角」や0点の行を出すと、確かめたように見える。"""
    return material is not Material.ABSENCE or bool(home or visitor)


@dataclass(frozen=True, slots=True)
class Materials:
    """1試合ぶんの材料。"""

    facts: tuple[Fact, ...]
    # 計算と逆にする理由に使える材料と、有利なチーム（PRC-pick）。互角の材料は入れない
    edges: Mapping[Material, Side]


@dataclass(frozen=True, slots=True)
class Tally:
    """勝ち、負け、引き分けの数と、得点、失点。"""

    wins: int = 0
    losses: int = 0
    draws: int = 0
    scored: int = 0
    allowed: int = 0

    @property
    def games(self) -> int:
        return self.wins + self.losses + self.draws

    @property
    def rate(self) -> float:
        """勝率。引き分けは数えない。"""
        decided = self.wins + self.losses
        return self.wins / decided if decided else 0.0

    @property
    def text(self) -> str:
        return record_text(self.wins, self.losses, self.draws)


def record_text(wins: int, losses: int, draws: int) -> str:
    """勝敗の書き方。引き分けは、あるときだけ書く。"""
    return f"{wins}勝{losses}敗" + (f"{draws}分" if draws else "")


@dataclass(frozen=True, slots=True)
class _Finding:
    """有利なほうの付いた、まだ番号のない材料。"""

    text: str
    favors: Side | None = None
    figure: Figure | None = None
    material: Material | None = None


@dataclass(frozen=True, slots=True)
class Earlier:
    """前の年までの記録。話だけに使い、計算には入れない。その試合の年の分は使わない。"""

    ledger: Ledger = field(default_factory=Ledger)
    awards: tuple[Award, ...] = ()
    # すぐ前の年の、全部の投手の登板。先発に絞るのは、材料を作るとき
    outings: tuple[Outing, ...] = ()
    # 選手の番号から引く
    careers: Mapping[str, Career] = field(default_factory=dict)


NOTHING_EARLIER = Earlier()


def materials_of(  # noqa: PLR0913 材料の元が、それぞれ別の記録のため
    plan: DayPlan,
    past: Sequence[GameRecord],
    moves: Iterable[RosterMove],
    forecast: Forecast,
    lineups: Mapping[Side, Sequence[Batter]],
    *,
    earlier: Earlier = NOTHING_EARLIER,
) -> Materials:
    """past と moves には、前の日までの分だけを渡す。"""
    # 「直近」は公式戦に限らず、終わった順に数える。「今季」の成績は公式戦だけにする
    every = _ordered(past)
    games = [x for x in every if x.competition in COUNTED]
    edges: dict[Material, Side] = {}
    found = list(_forecast_facts(plan, forecast))
    for starter in plan.starters:
        batters = lineups.get(starter.side.other, ())
        found += (
            replace(x, material=Material.STARTER)
            for x in (
                *_starter_facts(plan, starter, games, every),
                *_last_year_facts(plan, starter, earlier.outings),
                *_duel_facts(plan, starter, earlier.ledger),
                *_starter_awards(plan, starter, earlier.awards),
                *_starter_career(plan, starter, earlier.careers),
                *_faced_facts(starter, batters, games),
            )
        )
    for side in Side:
        found += _hot_facts(plan.key.team_of(side), lineups.get(side, ()), every)
        found += _batter_awards(plan, side, lineups.get(side, ()), earlier.awards)
        found += _batter_careers(plan, side, lineups.get(side, ()), earlier.careers)
    for material, one in (
        (Material.MATCHUP, _meeting(plan, games)),
        (Material.MATCHUP, _old_meeting(plan, earlier.ledger)),
        (Material.FORM, _form(plan, every)),
        (Material.BULLPEN, _bullpen(plan, every)),
        (Material.JINX, _weekday(plan, games)),
    ):
        if one:
            found.append(replace(one, material=material))
            if one.favors:
                edges[material] = one.favors
    found += (replace(x, material=Material.PARK) for x in _park_facts(plan, games))
    found += _move_facts(plan, moves)
    facts = (
        Fact(f"f{i}", x.text, NPB, x.favors, x.figure, x.material) for i, x in enumerate(found, 1)
    )
    return Materials(tuple(facts), edges)


def story_facts(stories: Iterable[Story]) -> Iterator[Fact]:
    """朝に調べた因縁。取得元の数字ではないので、スイッチで止める印は付けない。"""
    for x in stories:
        yield Fact("", f"{STORY_LABEL}{x.fact}", frozenset(), links=x.links)


def _ordered(past: Iterable[GameRecord]) -> list[GameRecord]:
    """成立した試合を、終わった順に。"""
    return sorted(
        (x for x in past if x.status.has_result),
        key=lambda x: (x.last_day, x.key.game_id),
    )


def _name(team: str) -> str:
    return SHORT_NAMES[team]


def _team_games(team: str, games: Iterable[GameRecord]) -> list[GameRecord]:
    return [x for x in games if x.key.side_of(team)]


def tally_of(team: str, games: Iterable[GameRecord]) -> Tally:
    total = Tally()
    for game in games:
        side, score = game.key.side_of(team), score_of(game)
        if side is None or score is None:
            continue
        won, drawn = score.winner is side, score.winner is None
        mine, theirs = _runs(score, side)
        total = Tally(
            total.wins + won,
            total.losses + (not won and not drawn),
            total.draws + drawn,
            total.scored + mine,
            total.allowed + theirs,
        )
    return total


def _runs(score: Score, side: Side) -> tuple[int, int]:
    return (score.home, score.visitor) if side is Side.HOME else (score.visitor, score.home)


def innings_text(outs: int) -> str:
    """アウトの数を、投球回の書き方に直す。"""
    whole, rest = divmod(outs, OUTS_PER_INNING)
    if not rest:
        return f"{whole}回"
    return f"{whole}回と3分の{rest}" if whole else f"3分の{rest}回"


def _era(lines: Iterable[PitchingLine]) -> str | None:
    """防御率。1つもアウトを取っていなければ空。"""
    rows = list(lines)
    outs = sum(x.outs for x in rows)
    if not outs:
        return None
    earned = sum(x.earned_runs for x in rows)
    return f"{earned * INNINGS_FOR_ERA * OUTS_PER_INNING / outs:.2f}"


def rate_text(hits: int, at_bats: int) -> str:
    """打率。「.312」の形（SCR-charts）。"""
    return f"{hits / at_bats:.3f}".removeprefix("0")


def day_text(day: date) -> str:
    """「5月3日」の形。"""
    return f"{day.month}月{day.day}日"


def _forecast_facts(plan: DayPlan, forecast: Forecast) -> Iterator[_Finding]:
    home, visitor = (_name(plan.key.team_of(x)) for x in (Side.HOME, Side.VISITOR))
    found = forecast.estimate
    last = "（昨季を含む）" if forecast.includes_last_season else ""
    yield _Finding(
        f"計算した得点の見込み{last}: {home} {found.home:.1f}点、{visitor} {found.visitor:.1f}点",
        leader(found.home, found.visitor),
    )
    top = "、".join(f"{x.home}-{x.visitor} が{share:.1f}%" for x, share in forecast.odds.top())
    yield _Finding(f"出やすいスコア（{home}の得点が先）: {top}")
    for part in found.parts:
        if not is_counted(part.material, part.home, part.visitor):
            continue
        gap = part.home - part.visitor
        name = PART_NAMES[part.material]
        if abs(gap) < EVEN_RUNS:
            yield _Finding(f"{name}: 互角")
        else:
            side = Side.HOME if gap > 0 else Side.VISITOR
            better = _name(plan.key.team_of(side))
            yield _Finding(f"{name}: {better}が{abs(gap):.2f}点有利", side)


def _outings(
    starter: Starter, games: Iterable[GameRecord]
) -> list[tuple[GameRecord, PitchingLine]]:
    """投げた試合を、投げた順に。続きを別の日にやった試合も、投げたのは始まった日とみる。"""
    found = (
        (game, line)
        for game in games
        for line in game.pitching
        if line.player_id == starter.player_id
    )
    return sorted(found, key=lambda x: x[0].key.game_date)


def _starter_facts(
    plan: DayPlan,
    starter: Starter,
    games: Sequence[GameRecord],
    every: Sequence[GameRecord],
) -> Iterator[_Finding]:
    """games は今季の公式戦。直近の先発と中何日かは、every の全部の試合から数える。"""
    who = starter_head(plan.key.team_of(starter.side), starter.name)
    if not starter.player_id:
        yield _Finding(f"{who}: 今季の登板なし")
        return
    season = _outings(starter, games)
    yield _Finding(
        f"{who}: 今季{_pitching_text([x for _, x in season])}"
        if season
        else f"{who}: 今季の登板なし"
    )
    opponent = plan.key.team_of(starter.side.other)
    met: list[PitchingLine] = []
    others: list[PitchingLine] = []
    for game, line in season:
        # 今季の途中で移った投手が、今日の相手で投げた試合は、相手との成績に入れない
        faced = game.key.side_of(opponent) is line.side.other
        (met if faced else others).append(line)
    if len(met) >= VERSUS_OUTINGS:
        yield _Finding(f"{versus_head(plan, starter)}: {_versus_text(met, others)}")
    outings = _outings(starter, every)
    recent = [(game, line) for game, line in outings if line.line_no == 1][-STARTER_GAMES:]
    if recent:
        each = "、".join(
            f"{day_text(game.key.game_date)}は{innings_text(line.outs)}で{line.runs}失点"
            for game, line in recent
        )
        era = _era(line for _, line in recent)
        yield _Finding(
            f"{who}の直近{len(recent)}試合の先発: {each}"
            + (f"。合わせて防御率{era}" if era else "")
        )
    if outings:
        rest = (plan.key.game_date - outings[-1][0].key.game_date).days - 1
        yield _Finding(f"{who}: 前の登板から中{rest}日")


def _versus_text(met: Sequence[PitchingLine], others: Sequence[PitchingLine]) -> str:
    """相手との成績。抑えたかを勝敗だけで決めさせないため、打たれた安打と、ほかの相手とも並べる。"""
    era = _era(others)
    return (
        f"{_pitching_text(met)}、被安打{sum(x.hits for x in met)}本"
        + (f"。勝敗は{standing(*_win_loss(met))}" if any(_win_loss(met)) else "")
        + (f"。ほかの相手には{_innings(others)}で防御率{era}" if era else "")
    )


def _last_year_facts(
    plan: DayPlan, starter: Starter, outings: Sequence[Outing]
) -> Iterator[_Finding]:
    """すぐ前の年の、通した成績と、今日の相手との成績。"""
    year = last_year(plan.key.game_date)
    own = [x for x in outings if x.season == year and x.line.player_id == starter.player_id]
    if not starter.player_id or not own:
        return
    team, opponent = _own_and_rival(plan, starter)
    whole = _pitching_text([x.line for x in own])
    yield _Finding(f"{starter_head(team, starter.name)}の{year}年の成績: {whole}")
    met = [x.line for x in own if x.opponent == opponent]
    if len(met) >= VERSUS_OUTINGS:
        others = [x.line for x in own if x.opponent != opponent]
        yield _Finding(f"{last_year_head(plan, starter)}: {_versus_text(met, others)}")


def starter_head(team: str, name: str) -> str:
    """先発の材料の書き出し。"""
    return f"{_name(team)}の先発 {name}"


def _batter_head(team: str, name: str) -> str:
    """打者の材料の書き出し。"""
    return f"{_name(team)}の{name}"


def _own_and_rival(plan: DayPlan, starter: Starter) -> tuple[str, str]:
    """先発のチームと、その相手。"""
    return plan.key.team_of(starter.side), plan.key.team_of(starter.side.other)


def versus_head(plan: DayPlan, starter: Starter) -> str:
    """先発と相手チームの相性の材料の、書き出し。答え合わせで、この材料を選び直すのに使う。"""
    own, opponent = _own_and_rival(plan, starter)
    return f"{starter_head(own, starter.name)}の今季の{_name(opponent)}戦"


def last_year_head(plan: DayPlan, starter: Starter) -> str:
    """すぐ前の年の相性の材料の、書き出し。答え合わせで、この材料を選び直すのに使う。"""
    own, opponent = _own_and_rival(plan, starter)
    year = last_year(plan.key.game_date)
    return f"{starter_head(own, starter.name)}の{year}年の{_name(opponent)}戦"


def duel_head(plan: DayPlan, starter: Starter) -> str:
    """前の年までの相性の材料の、書き出し。答え合わせで、この材料を選び直すのに使う。"""
    own, opponent = _own_and_rival(plan, starter)
    return f"{starter_head(own, starter.name)}の前の年までの{_name(opponent)}戦"


def ground_head(plan: DayPlan, starter: Starter) -> str:
    """前の年までの球場別の材料の、書き出し。答え合わせで、この材料を選び直すのに使う。"""
    own, _ = _own_and_rival(plan, starter)
    return f"{starter_head(own, starter.name)}の前の年までの{plan.place}での試合"


def _duel_facts(plan: DayPlan, starter: Starter, ledger: Ledger) -> Iterator[_Finding]:
    own, opponent = _own_and_rival(plan, starter)
    season = plan.key.game_date.year
    if text := duel_text(ledger, season, own, starter.name, opponent):
        yield _Finding(f"{duel_head(plan, starter)}: {text}")
    if text := ground_text(ledger, season, own, starter.name, plan.place):
        yield _Finding(f"{ground_head(plan, starter)}: {text}")


def _starter_awards(plan: DayPlan, starter: Starter, awards: Sequence[Award]) -> Iterator[_Finding]:
    text = awards_text(awards, plan.key.game_date.year, starter.player_id or "")
    if text:
        own = plan.key.team_of(starter.side)
        yield _Finding(f"{starter_head(own, starter.name)}の表彰歴: {text}")


def _batter_awards(
    plan: DayPlan, side: Side, batters: Sequence[Batter], awards: Sequence[Award]
) -> Iterator[_Finding]:
    """予測したスタメンの中の、賞を受けた選手。"""
    team = plan.key.team_of(side)
    for batter in batters:
        if text := awards_text(awards, plan.key.game_date.year, batter.player_id):
            yield _Finding(f"{_batter_head(team, batter.name)}の表彰歴: {text}")


def _starter_career(
    plan: DayPlan, starter: Starter, careers: Mapping[str, Career]
) -> Iterator[_Finding]:
    career = careers.get(starter.player_id or "")
    if career is None:
        return
    who = starter_head(plan.key.team_of(starter.side), starter.name)
    if career.draft:
        yield _Finding(f"{who}のドラフト: {career.draft}")
    yield from _old_club(plan, starter.side, who, career)


def _batter_careers(
    plan: DayPlan, side: Side, batters: Sequence[Batter], careers: Mapping[str, Career]
) -> Iterator[_Finding]:
    """予測したスタメンの中の、今日の相手が古巣の選手。"""
    team = plan.key.team_of(side)
    for batter in batters:
        if career := careers.get(batter.player_id):
            yield from _old_club(plan, side, _batter_head(team, batter.name), career)


def _old_club(plan: DayPlan, side: Side, who: str, career: Career) -> Iterator[_Finding]:
    opponent = plan.key.team_of(side.other)
    if years := years_at(career, opponent, plan.key.game_date.year):
        rival = _name(opponent)
        yield _Finding(f"{who}の古巣: 今日の相手の{rival}。1軍の成績がある年は{years}")


def _old_meeting(plan: DayPlan, ledger: Ledger) -> _Finding | None:
    """前の年までの対戦成績。話だけに使い、有利なほうは決めない。"""
    home, visitor = plan.key.home, plan.key.visitor
    text = meeting_text(ledger, plan.key.game_date.year, home, visitor)
    if text is None:
        return None
    return _Finding(f"前の年までの{_name(visitor)}との対戦成績: {_name(home)}から見て{text}")


def _innings(rows: Iterable[PitchingLine]) -> str:
    return innings_text(sum(x.outs for x in rows))


def _win_loss(rows: Sequence[PitchingLine]) -> tuple[int, int]:
    return (
        sum(x.decision is Decision.WIN for x in rows),
        sum(x.decision is Decision.LOSS for x in rows),
    )


def _pitching_text(rows: Sequence[PitchingLine]) -> str:
    """投げた試合を合わせた成績。"""
    wins, losses = _win_loss(rows)
    era = _era(rows)
    return (
        f"{len(rows)}試合に登板、{wins}勝{losses}敗、{_innings(rows)}"
        + (f"、防御率{era}" if era else "")
        + f"、{sum(x.strikeouts for x in rows)}奪三振"
    )


def _batting(
    players: Iterable[str], games: Iterable[GameRecord], pitcher: str | None = None
) -> dict[str, tuple[int, int, int]]:
    """選手ごとの打数、安打、本塁打。pitcher を渡すと、その投手との打席だけを数える。"""
    wanted = set(players)
    found: defaultdict[str, tuple[int, int, int]] = defaultdict(lambda: (0, 0, 0))
    for game in games:
        for play in game.plays:
            if play.batter_id not in wanted or play.kind in NOT_AT_BAT:
                continue
            if pitcher is None or play.pitcher_id == pitcher:
                at_bats, hits, homers = found[play.batter_id]
                found[play.batter_id] = (
                    at_bats + 1,
                    hits + (play.kind in HITS),
                    homers + (play.kind is Kind.HOME_RUN),
                )
    return dict(found)


def _batting_text(name: str, at_bats: int, hits: int, homers: int) -> str:
    return f"{name} {at_bats}打数{hits}安打" + (f"（本塁打{homers}本）" if homers else "")


def _faced_facts(
    starter: Starter, batters: Sequence[Batter], games: Sequence[GameRecord]
) -> Iterator[_Finding]:
    """予測したスタメンの、今日の先発との成績。"""
    if not starter.player_id:
        return
    names = {x.player_id: x.name for x in batters}
    found = _batting(names, games, starter.player_id)
    at_bats, hits = (sum(x[i] for x in found.values()) for i in (0, 1))
    if at_bats < FACED_AT_BATS:
        return
    best = sorted(found.items(), key=lambda x: (-x[1][1], x[1][0], x[0]))[:SHOWN_BATTERS]
    each = "、".join(_batting_text(names[player], *counts) for player, counts in best)
    title = f"予測したスタメンの、{starter.name}との今季の成績"
    yield _Finding(
        f"{title}: 合わせて{at_bats}打数{hits}安打、打率{rate_text(hits, at_bats)}。{each}",
        figure=Hits(title, tuple(HitRow(names[x], y[0], y[1]) for x, y in best)),
    )


@dataclass(frozen=True, slots=True)
class LineupRow:
    """予測したスタメンの1人の、画面に出す成績。"""

    name: str
    # 直近5試合の打率。打数がなければ空
    recent_average: float | None
    # 今日の相手先発との、今季の成績
    versus_starter: str
    doubtful: bool


def lineup_rows(
    plan: DayPlan, lineups: Mapping[Side, Sequence[Batter]], past: Iterable[GameRecord]
) -> Mapping[Side, tuple[LineupRow, ...]]:
    """past には、前の日までの分だけを渡す。"""
    every = _ordered(past)
    counted = [x for x in every if x.competition in COUNTED]
    pitchers = {x.side: x.player_id for x in plan.starters}
    rows = {}
    for side, batters in lineups.items():
        ids = [x.player_id for x in batters]
        recent = _batting(ids, _team_games(plan.key.team_of(side), every)[-HOT_GAMES:])
        pitcher = pitchers.get(side.other)
        faced = _batting(ids, counted, pitcher) if pitcher else {}
        rows[side] = tuple(
            LineupRow(
                x.name,
                recent[x.player_id][1] / recent[x.player_id][0] if x.player_id in recent else None,
                "{}打数{}安打".format(*faced[x.player_id]) if x.player_id in faced else "対戦なし",
                x.doubtful,
            )
            for x in batters
        )
    return rows


def _hot_facts(
    team: str, batters: Sequence[Batter], games: Sequence[GameRecord]
) -> Iterator[_Finding]:
    """予測したスタメンの、直近5試合の打撃。打率の高い順。打っていない日もあるので、よいとは書かない。"""
    names = {x.player_id: x.name for x in batters}
    recent = _team_games(team, games)[-HOT_GAMES:]
    found = {x: y for x, y in _batting(names, recent).items() if y[0] >= HOT_AT_BATS}
    best = sorted(found.items(), key=lambda x: (-x[1][1] / x[1][0], x[0]))[:SHOWN_BATTERS]
    if not best:
        return
    title = f"{_name(team)}の直近{len(recent)}試合の打撃（打率の高い順）"
    each = "、".join(
        f"{_batting_text(names[player], *counts)}、打率{rate_text(counts[1], counts[0])}"
        for player, counts in best
    )
    yield _Finding(
        f"{title}: {each}",
        figure=Hits(title, tuple(HitRow(names[x], y[0], y[1]) for x, y in best)),
    )


def _records(title: str, rows: Mapping[str, Tally]) -> Records:
    return Records(title, tuple(RecordRow(x, y.wins, y.losses, y.draws) for x, y in rows.items()))


def _sides(plan: DayPlan) -> tuple[tuple[Side, str], ...]:
    """画面と同じく、ホームを先に並べる。"""
    return tuple((x, plan.key.team_of(x)) for x in (Side.HOME, Side.VISITOR))


def _meeting(plan: DayPlan, games: Sequence[GameRecord]) -> _Finding | None:
    """今季の対戦成績。勝ちの多いほうが有利。"""
    home, visitor = plan.key.home, plan.key.visitor
    met = [x for x in _team_games(home, games) if x.key.side_of(visitor)]
    if not met:
        return None
    tally = tally_of(home, met)
    title = "今季の対戦成績"
    return _Finding(
        f"{title}: {_name(home)}から見て{tally.text}。"
        f"得点は{_name(home)} {tally.scored}点、{_name(visitor)} {tally.allowed}点",
        leader(tally.wins, tally.losses),
        _records(title, {_name(home): tally}),
    )


def _form(plan: DayPlan, games: Sequence[GameRecord]) -> _Finding | None:
    """直近10試合の勝敗と得失点。勝ちの多いほうが有利。両チームが10試合に届くまでは決めない。"""
    found = {
        side: tally_of(team, _team_games(team, games)[-FORM_GAMES:]) for side, team in _sides(plan)
    }
    if not all(x.games for x in found.values()):
        return None
    names = {side: _name(team) for side, team in _sides(plan)}
    count = max(x.games for x in found.values())
    title = f"直近{count}試合の勝敗"
    # 試合の数が違うと、多いほうが勝ち数で得をする
    even = min(x.games for x in found.values()) == FORM_GAMES
    each = "、".join(
        f"{names[side]} {x.text}（得点{x.scored}点、失点{x.allowed}点）"
        for side, x in found.items()
    )
    return _Finding(
        f"{title}: {each}",
        leader(found[Side.HOME].wins, found[Side.VISITOR].wins) if even else None,
        _records(title, {names[side]: x for side, x in found.items()}),
    )


def _bullpen(plan: DayPlan, games: Sequence[GameRecord]) -> _Finding | None:
    """直近5試合の救援。投げた回の少ないほうが有利。両チームが5試合に届くまでは決めない。"""
    texts = []
    loads: dict[Side, int] = {}
    even = True
    for side, team in _sides(plan):
        recent = _team_games(team, games)[-BULLPEN_GAMES:]
        if not recent:
            return None
        lines = [
            x
            for game in recent
            for x in game.pitching
            if x.line_no > 1 and x.side is game.key.side_of(team)
        ]
        outs, runs = sum(x.outs for x in lines), sum(x.runs for x in lines)
        loads[side] = outs
        even = even and len(recent) == BULLPEN_GAMES
        texts.append(
            f"{_name(team)}は直近{len(recent)}試合でのべ{len(lines)}人、"
            f"{innings_text(outs)}、{runs}失点"
        )
    # 少ないほうが有利なので、相手の側の数で比べる
    better = leader(loads[Side.VISITOR], loads[Side.HOME]) if even else None
    return _Finding(f"救援の疲れ: {'。'.join(texts)}", better)


def _weekday(plan: DayPlan, games: Sequence[GameRecord]) -> _Finding | None:
    """その曜日の成績。両チームとも5試合以上あるときだけ、勝率の高いほうを有利と見る。"""
    day = plan.key.game_date.weekday()
    same = [x for x in games if x.key.game_date.weekday() == day]
    found = {side: tally_of(team, same) for side, team in _sides(plan)}
    if min(x.games for x in found.values()) < JINX_GAMES:
        return None
    names = {side: _name(team) for side, team in _sides(plan)}
    title = f"今季の{WEEKDAYS[day]}曜日の成績"
    each = "、".join(f"{names[side]} {x.games}試合で{x.text}" for side, x in found.items())
    return _Finding(
        f"ジンクス。{title}: {each}",
        leader(found[Side.HOME].rate, found[Side.VISITOR].rate),
        _records(title, {names[side]: x for side, x in found.items()}),
    )


def _park_facts(plan: DayPlan, games: Sequence[GameRecord]) -> Iterator[_Finding]:
    """今日の球場での成績。有利なほうは決めない。ホームの試合が多いチームに偏るため。"""
    same = [x for x in games if x.place == plan.place]
    for _, team in _sides(plan):
        tally = tally_of(team, same)
        if tally.games >= JINX_GAMES:
            yield _Finding(
                f"ジンクス。{_name(team)}の今季の{plan.place}: {tally.games}試合で{tally.text}"
            )


def _move_facts(plan: DayPlan, moves: Iterable[RosterMove]) -> Iterator[_Finding]:
    """直近1週間の登録と抹消。"""
    recent = [x for x in moves if _is_recent(plan, x)]
    words = {MoveKind.REGISTERED: "登録", MoveKind.REMOVED: "抹消"}
    for _, team in _sides(plan):
        each = "、".join(
            f"{x.name}（{x.position}）を{day_text(x.move_date)}に{words[x.kind]}{_why(x)}"
            for x in recent
            if x.team == team
        )
        if each:
            yield _Finding(f"{_name(team)}の公示: {each}")


def absent_of(plan: DayPlan, moves: Iterable[RosterMove]) -> Mapping[Side, tuple[RosterMove, ...]]:
    """直近1週間に抜けて、まだ戻っていない選手。画面に、理由と出典を並べる。"""
    gone = still_out(x for x in moves if _is_recent(plan, x))
    return {side: tuple(x for x in gone if x.team == team) for side, team in _sides(plan)}


def _is_recent(plan: DayPlan, move: RosterMove) -> bool:
    return 0 < (plan.key.game_date - move.move_date).days <= MOVE_DAYS


def _why(move: RosterMove) -> str:
    """抜けた理由。報道で分かったものだけを事実として書く。"""
    if move.kind is not MoveKind.REMOVED:
        return ""
    return f"（報道による理由: {move.reason}）" if move.reason else "（理由は確認できず）"


def renumbered(facts: Iterable[Fact]) -> tuple[Fact, ...]:
    """いくつかの材料をつないだあとに、番号を振り直す。"""
    return tuple(replace(x, fact_id=f"f{i}") for i, x in enumerate(facts, 1))
