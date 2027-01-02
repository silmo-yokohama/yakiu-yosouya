# 仕様: docs/development/quality.md#テスト
"""架空の見本。球団も選手も試合も作り物で、取得元のページの写しではない。"""

import json
import sqlite3
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

import httpx2
from anthropic import Anthropic

from yakiu.store.database import Cursor, Value
from yakiu.store.migrate import migrate

TEAMS = {"港町カモメーズ": "kmm", "山里ヤマネコズ": "ymn"}
HOME, VISITOR = "港町カモメーズ", "山里ヤマネコズ"
DAY = date(2031, 5, 3)
# 1回を3人で終える攻撃
QUIET = (("遊ゴロ", "三　振", "中　飛"), 0)
# 3人目までに1点が入り、6人で終える攻撃
ONE_RUN = (("四　球", "投犠打", "右中２①", "三　振", "左　飛"), 1)
SLOTS = 9
type Inning = tuple[Sequence[str], int]


@dataclass(slots=True)
class Pitcher:
    """架空の投手。batters が 0 なら、残りの打者を全部受け持つ。"""

    name: str
    mark: str = ""
    batters: int = 0


@dataclass(slots=True)
class Team:
    """片方のチームの1試合。攻撃と、投げた投手。"""

    attack: Sequence[Inning]
    pitchers: Sequence[Pitcher] = field(default_factory=lambda: [Pitcher("先発")])
    # 打順と、その人が出てくる回。それまでの選手と代わる
    pinch: tuple[int, int] | None = None


def _player(name: str, number: int) -> str:
    return f'<td class="player"><a href="/bis/players/{number}.html">{name}</a></td>'


def _cells(values: Sequence[object], tag: str = "td") -> str:
    return "".join(f"<{tag}>{value}</{tag}>" for value in values)


def _rbi(text: str) -> int:
    return "①②③④".find(text[-1]) + 1


def _is_hit(text: str) -> bool:
    return any(word in text for word in ("安", "２", "３", "本"))


def _no_at_bat(text: str) -> bool:
    return any(word in text for word in ("球", "敬遠", "犠"))


def _outs(text: str) -> int:
    if "併打" in text:
        return 2
    return int(not _is_hit(text) and not any(word in text for word in ("球", "敬遠", "失", "野")))


def _bat(team: Team, base: int) -> str:
    """打撃成績の表。"""
    heads: list[str] = []
    grid: dict[tuple[int, int], str] = {}
    scored: Counter[int] = Counter()
    slot = 0
    for inning, (results, runs) in enumerate(team.attack, 1):
        for index, text in enumerate(results):
            if index % SLOTS == 0:
                heads.append(str(inning) if index == 0 else "&nbsp;")
            who = slot + SLOTS * (team.pinch == (slot + 1, inning))
            grid[who, len(heads) - 1] = text
            # 得点は、その回の先頭の打者に全部付ける
            scored[who] += runs if index == 0 else 0
            slot = (slot + 1) % SLOTS
    rows = []
    for order in range(SLOTS):
        for who in (order, order + SLOTS):
            mine = [text for (row, _), text in sorted(grid.items()) if row == who]
            if who >= SLOTS and not mine:
                continue
            counts = [
                sum(not _no_at_bat(text) for text in mine),
                scored[who],
                sum(_is_hit(text) for text in mine),
                sum(_rbi(text) for text in mine),
                0,
            ]
            rows.append(
                "<tr>"
                + _cells([order + 1, "(指)"] if who < SLOTS else ["&nbsp;", "打 "])
                + _player(f"見本{who + 1}", base + who)
                + _cells(counts)
                + _cells([grid.get((who, column), "-") for column in range(len(heads))])
                + "</tr>"
            )
    titles = ["&nbsp;", "守備", "選手", "打数", "得点", "安打", "打点", "盗塁", *heads]
    return f"<thead><tr>{_cells(titles, 'th')}</tr></thead><tbody>{''.join(rows)}</tbody>"


def _pitch(team: Team, base: int, faced: Sequence[str], runs: int) -> str:
    rows = []
    start = 0
    for index, pitcher in enumerate(team.pitchers):
        count = pitcher.batters or len(faced) - start
        mine = faced[start : start + count]
        start += count
        # 失点は、最初の投手に全部付ける
        lost = runs if index == 0 else 0
        counts = [
            sum(_is_hit(x) for x in mine),
            sum("本" in x for x in mine),
            sum("四" in x for x in mine),
            sum("死" in x for x in mine),
            sum("振" in x for x in mine),
            *(0, 0, lost, lost),
        ]
        outs = sum(_outs(x) for x in mine)
        part = ["&nbsp;", ".1", ".2"][outs % 3]
        length = f"<table><tbody><tr><th>{outs // 3}</th><td>{part}</td></tr></tbody></table>"
        rows.append(
            f"<tr><td>\n{pitcher.mark}\n</td>{_player(pitcher.name, base + index)}"
            f"{_cells([10, count])}<td>{length}</td>{_cells(counts)}</tr>"
        )
    titles = ["&nbsp;", "投手", "投球数", "打者", "投球回", "安打", "本塁打", "四球", "死球"]
    titles += ["三振", "暴投", "ボーク", "失点", "自責点"]
    return f"<thead><tr>{_cells(titles, 'th')}</tr></thead><tbody>{''.join(rows)}</tbody>"


def _line(name: str, runs: Sequence[object], columns: int, total: int) -> str:
    blanks = [""] * (columns - len(runs))
    return f"<tr>{_cells([name], 'th')}{_cells([*runs, *blanks, total, 0, 0])}</tr>"


def _home_runs(visitor: Team, home: Team) -> list[object]:
    """ホームの回ごとの得点。裏をしなかった回は x、サヨナラの回は得点に x が付く。"""
    runs: list[object] = [runs for _, runs in home.attack]
    if len(home.attack) < len(visitor.attack):
        return [*runs, "x"]
    if len(home.attack) >= SLOTS and _total(home) > _total(visitor):
        return [*runs[:-1], f"{runs[-1]}x"]
    return runs


def _total(team: Team) -> int:
    return sum(runs for _, runs in team.attack)


def box_html(
    visitor: Team,
    home: Team,
    day: date = DAY,
    round_no: int = 4,
    status: str = "試合終了",
) -> str:
    """架空の「投打成績」のページ。"""
    columns = max(9, len(visitor.attack), len(home.attack))
    faced = [[x for results, _ in team.attack for x in results] for team in (visitor, home)]
    return f"""<!-- 架空の見本 --><html><body>
<div class="game_tit"><time>{day.year}年{day.month}月{day.day}日（土）</time>
<span class="place">見　本</span>
<h3>【見本リーグ公式戦】 {HOME} vs {VISITOR}
{round_no}回戦 </h3></div>
<p class="game_info">【{status}】 ◇開始 14:00</p>
<table id="tablefix_ls"><thead><tr>
{_cells(["&nbsp;", *range(1, columns + 1)], "th")}{_cells(["計", "H", "E"])}</tr></thead>
<tbody>{_line(VISITOR, [runs for _, runs in visitor.attack], columns, _total(visitor))}
{_line(HOME, _home_runs(visitor, home), columns, _total(home))}</tbody></table>
<table id="tablefix_t_b">{_bat(visitor, 100)}</table>
<table id="tablefix_t_p">{_pitch(visitor, 300, faced[1], _total(home))}</table>
<table id="tablefix_b_b">{_bat(home, 200)}</table>
<table id="tablefix_b_p">{_pitch(home, 400, faced[0], _total(visitor))}</table>
</body></html>"""


def won(mark: str) -> list[Pitcher]:
    return [Pitcher("先発", mark)]


def home_win(day: date = DAY, round_no: int = 4) -> str:
    """ホームが1対0で勝ち、9回の裏をしなかった試合。"""
    return box_html(
        Team([QUIET] * 9, won("●")),
        Team([ONE_RUN, *[QUIET] * 7], won("○")),
        day=day,
        round_no=round_no,
    )


def schedule_row(
    day: date,
    round_no: int,
    score: tuple[int, int] | None = None,
    cancel: str = "",
    decided: tuple[str, str] | None = None,
) -> str:
    """日程の1行。score はホーム、ビジターの順。decided は勝ち投手と負け投手。"""
    inner = f'<div class="cancel">{cancel}</div>' if cancel else ""
    if score:
        inner = (
            f'<div class="score1">{score[0]}</div><div class="state">-</div>'
            f'<div class="score2">{score[1]}</div>'
        )
    link = f"/scores/{day.year}/{day:%m%d}/kmm-ymn-{round_no:02}/"
    marks = zip(("勝：", "敗："), decided, strict=True) if decided else ()
    pits = "".join(f'<div class="pit">\n {mark}{name} </div>' for mark, name in marks)
    return f"""<tr id="date{day:%m%d}"><td><div class="team1">カモメ</div>
<a href="{link}">{inner}</a><div class="team2">ヤマネコ</div></td>
<td><div class="place">見　本</div><div class="time">14:00</div></td><td>{pits}</td></tr>"""


def empty_row(day: date) -> str:
    return f'<tr id="date{day:%m%d}"><th>{day.day}</th><td>&nbsp;</td></tr>'


def schedule_html(*rows: str, year: int = DAY.year) -> str:
    """架空の「試合日程・結果」のページ。"""
    titles = ["月日", "対戦カード", "球場・開始時間 ", "備考", "予告先発／責任投手"]
    return f"""<!-- 架空の見本 --><h4>{year}年</h4><div id="schedule_detail"><table>
<thead><tr>{_cells(titles, "th")}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>"""


def pitchers_html(team: str, *rows: tuple[str, int, int], year: int = DAY.year) -> str:
    """架空の「球団別の個人投手成績」のページ。rows は名前、勝ち、負け。"""
    body = "".join(
        f"<tr><td><sup>*</sup>{name}</td>{_cells(['20', str(won), str(lost), '0'])}</tr>"
        for name, won, lost in rows
    )
    return f"""<!-- 架空の見本 --><h3><span>{year}年度 {team}</span></h3>
<table><tr>{_cells(["選手", "登板", "勝利", "敗北", "セーブ"], "th")}</tr>{body}</table>"""


def award_html(player: str, title: str, *details: str) -> str:
    """架空の、表彰選手1人ぶん。"""
    lines = "".join(f'<dd class="comment">{x}</dd>' for x in details)
    return f"""<a href="https://npb.jp/bis/players/{player}.html"><div><h6>{title}</h6>
<dl><dt class="name">見本 太郎</dt><dd class="team">（見本）</dd>{lines}
<dd class="team_img_1"><img src="見本.gif"></dd></dl></div></a>"""


def awards_html(year: int, *winners: str) -> str:
    """架空の「表彰選手」のページ。"""
    return f"""<!-- 架空の見本 --><h3><span>{year}年度 表彰選手（見本リーグ）</span></h3>
<h6>最優秀監督賞</h6><a href="/bis/teams/見本.html"><h6>優秀監督賞</h6></a>{"".join(winners)}"""


def player_html(draft: str, *years: tuple[int, str]) -> str:
    """架空の、投手のページ。投手成績と打撃成績の両方に、同じ年が並ぶ。"""
    rows = "".join(
        f"""<tr class="registerStats"><td class="year">{year}</td><td class="team">{club}</td>
<td><table><tr><th>10</th><td>.1</td></tr></table></td></tr>"""
        for year, club in years
    )
    total = '<tr><th class="year"></th><th class="team">通 算</th><th>10</th></tr>'
    tables = "".join(
        f'<table id="{x}">{rows}{total}</table>' for x in ("tablefix_p", "tablefix_b") if years
    )
    return f"""<!-- 架空の見本 --><section id="pc_bio"><table>
<tr><th>ポジション</th><td>投手</td></tr><tr><th>ドラフト</th><td>{draft}</td></tr></table>
</section><section id="pc_stats">{tables}</section>"""


def starters_html(day: date, *units: str) -> str:
    """架空の「予告先発」のページ。"""
    body = "".join(units) or "試合が予定されていません。"
    return f"""<!-- 架空の見本 --><div class="menu unit"><ul></ul></div><div class="contents">
<h4>{day.month}月{day.day}日の予告先発投手</h4>{body}</div>"""


def starter_unit(home: str, visitor: str, round_no: int = 4, player: str = "") -> str:
    """player を渡すと、ホームの先発に選手のページへのリンクが付く。"""
    profile = f'<a href="{player}">成績</a>' if player else ""
    link = f"/scores/2031/0503/kmm-ymn-{round_no:02}/"
    return f"""<div class="unit"><a class="link_box" href="{link}"></a>
<div class="team_left"><img alt="{HOME}"><span>{home}</span>{profile}</div>
<div class="team_right"><img alt="{VISITOR}"><span>{visitor}</span></div>
<div class="info">見本</div></div>"""


def moves_html(day: date, *boxes: str) -> str:
    """架空の公示のページ。"""
    return f"""<!-- 架空の見本 -->
<h4>{day.year}年{day.month}月{day.day}日の出場選手登録、登録抹消</h4>{"".join(boxes)}"""


def moves_box(kind: str, name: str, number: int) -> str:
    return f"""<div class="half_inner_wrap"><h5>{kind}</h5><table><tr><td>{HOME}</td>
<td>投手</td><td>99</td><td><a href="/bis/players/{number}.html">{name}</a></td></tr>
</table></div>"""


def claude_reply(*content: dict[str, object], stop: str = "end_turn") -> httpx2.Response:
    """Claude API の返事。"""
    return httpx2.Response(
        200,
        json={
            "id": "msg_sample",
            "type": "message",
            "role": "assistant",
            "model": "sample",
            "content": list(content),
            "stop_reason": stop,
            "stop_sequence": None,
            "usage": {"input_tokens": 20, "output_tokens": 5},
        },
    )


class ScriptedClaude:
    """決めた順に返す、架空の Claude API。足りなくなったら失敗する。"""

    def __init__(self, *replies: object) -> None:
        # 辞書は、決めた形の返事として、文に直して返す
        self._replies = list(replies)
        self.calls: list[dict[str, object]] = []

    def _take(self, sent: httpx2.Request) -> httpx2.Response:
        self.calls.append(json.loads(sent.content))
        reply = self._replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, httpx2.Response):
            return reply
        return claude_reply({"type": "text", "text": json.dumps(reply, ensure_ascii=False)})

    @property
    def client(self) -> Anthropic:
        http = httpx2.Client(transport=httpx2.MockTransport(self._take))
        return Anthropic(api_key="sample", http_client=http, max_retries=0)


class _SqliteCursor:
    """テストの間だけ、値を入れる所の印を SQLite の書き方に替える。"""

    def __init__(self, cursor: sqlite3.Cursor) -> None:
        self._cursor = cursor

    def execute(self, query: str, params: Sequence[Value] = (), /) -> object:
        return self._cursor.execute(_sqlite(query), _plain(params))

    def executemany(self, query: str, params: Sequence[Sequence[Value]], /) -> object:
        return self._cursor.executemany(_sqlite(query), [_plain(x) for x in params])

    def fetchall(self) -> Sequence[Sequence[Value]]:
        return self._cursor.fetchall()


def _sqlite(query: str) -> str:
    # SQLite は、項目を足す文に IF NOT EXISTS を書けない
    return query.replace("%s", "?").replace("ADD COLUMN IF NOT EXISTS", "ADD COLUMN")


def _plain(params: Sequence[Value]) -> list[str | int | None]:
    plain: list[str | int | None] = []
    for value in params:
        if isinstance(value, date):
            plain.append(value.isoformat())
        elif value is None or isinstance(value, str | int):
            plain.append(value)
        else:
            raise TypeError
    return plain


class MemoryDatabase:
    """メモリの中だけのデータベース。形は、本番と同じ migrations のファイルから作る。"""

    def __init__(self) -> None:
        self.raw = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_DECLTYPES)
        migrate(self)

    def cursor(self) -> Cursor:
        return _SqliteCursor(self.raw.cursor())

    def commit(self) -> None:
        self.raw.commit()

    def rollback(self) -> None:
        self.raw.rollback()

    def count(self, query: str) -> int:
        return int(self.raw.execute(query).fetchone()[0])


sqlite3.register_converter(
    "DATE", lambda raw: datetime.fromisoformat(raw.decode()).replace(tzinfo=UTC).date()
)
sqlite3.register_converter("BOOLEAN", lambda raw: raw == b"1")


def navi_week_html(day: date, *games: tuple[int, str, str]) -> str:
    """架空の、スポーツナビの1週間の日程。試合は day の日だけ。番号と、2球団の短い呼び名。"""
    rows = "".join(
        f"""<tr>{{head}}<td><div class="bb-scheduleTable__homeName">
<a href="/t/1">{home}</a></div>
<a href="/npb/game/{number}/index">見本</a>
<div class="bb-scheduleTable__awayName"><a href="/t/2">{visitor}</a></div></td></tr>"""
        for number, home, visitor in games
    )
    monday = day - timedelta(days=day.weekday())
    bodies = ""
    for one in (monday + timedelta(days=x) for x in range(7)):
        head = f"<th>{one.month}月{one.day}日（見）</th>"
        body = rows.replace("{head}", head, 1).replace("{head}", "") if one == day else ""
        bodies += f"<tbody>{body or f'<tr>{head}<td>試合はありません</td></tr>'}</tbody>"
    other = '<!-- 架空の見本 --><a href="/npb/game/999/index">見本</a>'
    return f'{other}<table id="wk_sche">{bodies}</table>'


def navi_at_bat_html(
    batter: str, pitcher: str, *pitches: tuple[str, str], last: str = "見本", bottom: bool = False
) -> str:
    """架空の、スポーツナビの1打席のページ。pitches は球種と球速、last は最後の球の結果。

    裏の回は、打者が左に来る。
    """
    rows = "".join(
        f"<tr>{_cells([i, i + 40, kind, speed, last if i == len(pitches) else 'ボール'])}</tr>"
        for i, (kind, speed) in enumerate(pitches, 1)
    )
    people = [("投手", pitcher), ("打者", batter)][:: -1 if bottom else 1]
    heads = "".join(f'<th colspan="2">{x}</th>' for x, _ in people)
    names = "".join(f'<td><a href="/p/1">{x}</a></td><td>右</td>' for _, x in people)
    return f"""<!-- 架空の見本 --><table><tr><th>見本</th></tr></table>
<table id="gm_rslt"><tr>{heads}</tr><tr>{names}</tr></table>
<table><tr><th colspan="2">投球数</th>{_cells(["球種", "球速", "結果"], "th")}</tr>{rows}</table>"""
