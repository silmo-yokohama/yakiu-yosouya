# 仕様: PRC-notes
# 設計: ARC-notes, ARC-guards
"""朝の予定タスクが書いた JSON を読む。

ネットで読んだ文が混ざりうるので、決めた形に合うものだけを受け取り、ほかは捨てる。
取得元のページと違い、形が違っても失敗にしない。調べ物がなくても、朝の予想は出すため。
"""

import json
import re
import unicodedata
from collections.abc import Callable, Collection, Iterator
from datetime import date
from itertools import combinations

from yakiu.domain.notes import Absence, Kpt, Link, Notes, Try, TryState

# 1日ぶんのファイルの大きさ。超えたら読まない
MAX_BYTES = 200_000
FACT_LETTERS = 60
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


def read_notes(
    body: bytes, day: date, *, players: Collection[str], games: Collection[str]
) -> Notes:
    """day の朝に書かれたファイルを読む。players と games は、調べるように頼んだ選手と試合。"""
    if len(body) > MAX_BYTES:
        return Notes(dropped=1)
    try:
        # 深い入れ子は RecursionError になる
        whole = _table(json.loads(body), {"date", "absences", "kpt"})
        if whole["date"] != day.isoformat():
            return Notes(dropped=1)
        absence_rows, kpt_rows = _list(whole["absences"]), _list(whole["kpt"])
    except (ValueError, RecursionError):
        return Notes(dropped=1)
    absences = {x.player_id: x for x in _each(absence_rows, lambda row: _absence(row, players))}
    kpts = {x.game_id: x for x in _each(kpt_rows, lambda row: _kpt(row, games))}
    return Notes(
        tuple(absences.values()),
        tuple(kpts.values()),
        len(absence_rows) + len(kpt_rows) - len(absences) - len(kpts),
    )


def _each[T](rows: list[object], read: Callable[[object], T]) -> Iterator[T]:
    """形に合うものだけを読む。1つが違っても、ほかは使う。"""
    for row in rows:
        try:
            yield read(row)
        except _ShapeError:
            continue


def _absence(row: object, players: Collection[str]) -> Absence:
    one = _table(row, {"playerId", "fact", "links"})
    links = tuple(_link(x) for x in _list(one["links"], MAX_LINKS))
    if not any(_apart(_host(x.url), _host(y.url)) for x, y in combinations(links, 2)):
        message = "出典が2か所ない"
        raise _ShapeError(message)
    return Absence(_known(one["playerId"], players), _text(one["fact"], FACT_LETTERS), links)


def _link(row: object) -> Link:
    one = _table(row, {"name", "url"})
    url = _text(one["url"], URL_LETTERS)
    if not _URL.fullmatch(url):
        message = "住所の形が違う"
        raise _ShapeError(message)
    return Link(_text(one["name"], NAME_LETTERS), url)


def _host(url: str) -> str:
    return url.removeprefix("https://").split("/")[0].removeprefix("www.")


def _apart(one: str, other: str) -> bool:
    """別々の報道元か。m.example.com と example.com は、同じ報道元の別の入口と見る。"""
    return not (f".{one}".endswith(f".{other}") or f".{other}".endswith(f".{one}"))


def _kpt(row: object, games: Collection[str]) -> Kpt:
    one = _table(row, {"gameId", "keep", "problem", "try"})
    return Kpt(
        _known(one["gameId"], games),
        tuple(_text(x, KPT_LETTERS) for x in _list(one["keep"], KPT_ITEMS)),
        tuple(_text(x, KPT_LETTERS) for x in _list(one["problem"], KPT_ITEMS)),
        tuple(_try(x) for x in _list(one["try"], KPT_ITEMS)),
    )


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
    """頼んだ選手か試合の番号。"""
    if not isinstance(value, str) or value not in asked:
        message = "頼んでいない番号"
        raise _ShapeError(message)
    return value
