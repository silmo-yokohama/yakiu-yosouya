# 仕様: PRC-notes
# 設計: ARC-notes, ARC-guards
"""朝の予定タスクが書いた JSON を読む。

ネットで読んだ文が混ざりうるので、決めた形に合うものだけを受け取り、ほかは捨てる。
取得元のページと違い、形が違っても失敗にしない。調べ物がなくても、朝の予想は出すため。
"""

import json
import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator
from datetime import date
from http.client import HTTPException
from itertools import combinations

from yakiu.domain.notes import Absence, Kpt, Link, Notes, Story, Try, TryState
from yakiu.domain.periods import KANJI_NUMBERS, has_only_periods
from yakiu.sources.fetch import OK, Opener

# 予定タスクが書くブランチ。公開のリポジトリなので、鍵なしで読める
NOTES_HOST = "raw.githubusercontent.com"
NOTES_BRANCH = "morning-notes"
# 大きさ、長さ、数の線は、ARC-notes の表のとおり
MAX_BYTES = 200_000
FACT_LETTERS = 60
STORY_LETTERS = 100
# 1試合の因縁の数の上限
MAX_STORIES = 8
NAME_LETTERS = 30
URL_LETTERS = 300
KPT_LETTERS = 200
# Keep、Problem、Try の、それぞれの数
KPT_ITEMS = 5
# 出典の数の上限
MAX_LINKS = 5
# 差し込みに使える文字
_MARKS = frozenset("<>`{}")
# 制御、書式、片割れ、私用、未割り当て、行と段落の区切り。人に見えない指示を書き足すのに使える
_HIDDEN = frozenset({"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"})
# 上の分類に入らない、見えない文字と、異体字の印
_BLANK = re.compile(
    "[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2800\u3164\uffa0\ufe00-\ufe0f\U000e0100-\U000e01ef]"
)
# 番号の付いた入口や、名前とパスワードの付いた住所は受け取らない
_URL = re.compile(r"https://((?:[a-z0-9-]+\.)+[a-z]{2,})(?:/[\w\-./~%?=&+,:;@!$*#]*)?", re.ASCII)


class _ShapeError(ValueError):
    """決めた形に合わない。この項目を捨てる。"""


def take_notes(day: date, opener: Opener) -> bytes | None:
    """day の朝のファイルを取る。まだないか、つながらなければ空。"""
    path = f"/silmo-yokohama/yakiu-yosouya/{NOTES_BRANCH}/notes/{day.isoformat()}.json"
    try:
        reply = opener(NOTES_HOST, path)
    except (OSError, HTTPException):
        return None
    return reply.body if reply.status == OK else None


def read_notes(
    body: bytes,
    day: date,
    *,
    players: Collection[str],
    games: Collection[str],
    playing: Collection[str],
) -> Notes | None:
    """day の朝に書かれたファイルを読む。ファイルごと捨てたら空。

    players と games は、理由か反省を待っている選手と試合。playing は、これから予想する試合。
    """
    if len(body) > MAX_BYTES:
        return None
    try:
        # 深い入れ子は RecursionError になる
        whole = _table(json.loads(body), {"date", "absences", "stories", "kpt"})
        if whole["date"] != day.isoformat():
            return None
        absence_rows, kpt_rows = _list(whole["absences"]), _list(whole["kpt"])
        story_rows = _list(whole["stories"])
    except (ValueError, RecursionError):
        return None
    absences = {x.player_id: x for x in _each(absence_rows, lambda row: _absence(row, players))}
    stories = _few(_each(story_rows, lambda row: _story(row, playing)))
    kpts = {x.game_id: x for x in _each(kpt_rows, lambda row: _kpt(row, games))}
    return Notes(
        tuple(absences.values()),
        stories,
        tuple(kpts.values()),
        sum(map(len, (absence_rows, story_rows, kpt_rows)))
        - sum(map(len, (absences, stories, kpts))),
    )


def _each[T](rows: list[object], read: Callable[[object], T]) -> Iterator[T]:
    """形に合うものだけを読む。1つが違っても、ほかは使う。"""
    for row in rows:
        try:
            yield read(row)
        except _ShapeError:
            continue


def _few(stories: Iterable[Story]) -> tuple[Story, ...]:
    """同じ文をまとめ、1試合ごとに先に書かれたものから上限まで残す。"""
    kept: dict[tuple[str, str], Story] = {}
    counts: Counter[str] = Counter()
    for x in stories:
        if (x.game_id, x.fact) not in kept and counts[x.game_id] < MAX_STORIES:
            kept[x.game_id, x.fact] = x
            counts[x.game_id] += 1
    return tuple(kept.values())


def _absence(row: object, players: Collection[str]) -> Absence:
    one = _table(row, {"playerId", "fact", "links"})
    return Absence(_known(one["playerId"], players), _fact(one["fact"]), _links(one["links"]))


def _story(row: object, playing: Collection[str]) -> Story:
    one = _table(row, {"gameId", "fact", "links"})
    # 年や勝敗の数が要るので、離脱の理由と違い、数は限らない
    fact = _text(one["fact"], STORY_LETTERS)
    # 予想の文にそのまま使うと、数字の確かめに通らず、文が丸ごと外れる
    if KANJI_NUMBERS.search(fact):
        message = "因縁の数が漢数字"
        raise _ShapeError(message)
    return Story(_known(one["gameId"], playing), fact, _links(one["links"]))


def _links(value: object) -> tuple[Link, ...]:
    links = tuple(_link(x) for x in _list(value, MAX_LINKS))
    # 2か所で一致したときだけ、事実として書く（PRC-notes）
    if not any(_apart(x.site, y.site) for x, y in combinations(links, 2)):
        message = "出典が2か所ない"
        raise _ShapeError(message)
    return links


def _fact(value: object) -> str:
    fact = _text(value, FACT_LETTERS)
    # 成績やスコアは、プログラムの数と見分けられなくなる
    if not has_only_periods(unicodedata.normalize("NFKC", fact)):
        message = "日付、期間、軍のほかの数がある"
        raise _ShapeError(message)
    return fact


def _link(row: object) -> Link:
    one = _table(row, {"name", "url"})
    url = _text(one["url"], URL_LETTERS)
    found = _URL.fullmatch(url)
    if found is None:
        message = "住所の形が違う"
        raise _ShapeError(message)
    return Link(_text(one["name"], NAME_LETTERS), url, found[1].removeprefix("www."))


def _apart(one: str, other: str) -> bool:
    """片方の入口の名前が、もう片方の下にないか。同じ会社の、並びの入口までは見分けない。"""
    return not (f".{one}".endswith(f".{other}") or f".{other}".endswith(f".{one}"))


def _kpt(row: object, games: Collection[str]) -> Kpt:
    one = _table(row, {"gameId", "keep", "problem", "try"})
    kpt = Kpt(
        _known(one["gameId"], games),
        tuple(_text(x, KPT_LETTERS) for x in _list(one["keep"], KPT_ITEMS)),
        tuple(_text(x, KPT_LETTERS) for x in _list(one["problem"], KPT_ITEMS)),
        tuple(_try(x) for x in _list(one["try"], KPT_ITEMS)),
    )
    # 残すと済みになり、もう頼まなくなる
    if not (kpt.keep or kpt.problem or kpt.tries):
        message = "反省が1つもない"
        raise _ShapeError(message)
    return kpt


def _try(row: object) -> Try:
    one = _table(row, {"text", "state"})
    state = one["state"]
    if state not in list(TryState):
        message = "決めていない状態"
        raise _ShapeError(message)
    return Try(_text(one["text"], KPT_LETTERS), TryState(str(state)))


def _table(value: object, names: set[str]) -> dict[str, object]:
    """項目が、決めたものと過不足なく合う表。"""
    if not isinstance(value, dict) or set(value) != names:
        message = "項目が違う"
        raise _ShapeError(message)
    return value


def _list(value: object, most: int | None = None) -> list[object]:
    if not isinstance(value, list) or (most is not None and len(value) > most):
        message = "並びの形か、数が違う"
        raise _ShapeError(message)
    return value


def _text(value: object, letters: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > letters:
        message = "文の長さが違う"
        raise _ShapeError(message)
    if _BLANK.search(value) or any(
        x in _MARKS or unicodedata.category(x) in _HIDDEN for x in value
    ):
        message = "使えない文字がある"
        raise _ShapeError(message)
    return value


def _known(value: object, asked: Collection[str]) -> str:
    """待っている選手か試合の番号。"""
    if not isinstance(value, str) or value not in asked:
        message = "待っていない番号"
        raise _ShapeError(message)
    return value
