# 仕様: PRC-materials, PRC-preseason
# 架空の見本。選手、番号、数字は、どれも作り物
import json
from typing import cast

import pytest

from yakiu.sources.basement import read_bundle_path, read_players, read_players_path
from yakiu.sources.page import PageError

BATTER: dict[str, object] = {
    "playerID": "90000001",
    "team": "神",
    "nameJ": "灯台 守",
    "Stats": {
        "war": {"WAR": 2.5, "batWAR": 3.0, "runnWAR": 0.5, "fldWAR": -1.0, "pitWAR": None},
        "bat": {"PA": 480.0},
        "fld": [{"POS": "LF", "Inn": 900.0}, {"POS": "DH", "Inn": 20.0}],
        "pit": {},
    },
}
PITCHER: dict[str, object] = {
    "playerID": "90000002",
    "team": "ソ",
    "nameJ": "石灯籠 `光`",
    "Stats": {
        "war": {"WAR": 1.9, "batWAR": None, "runnWAR": None, "fldWAR": None, "pitWAR": 1.9},
        "bat": {},
        "fld": [],
        "pit": {"total": {"IP": 101.3, "FIP-": 82.5}},
    },
}


def script(*rows: object) -> str:
    text = json.dumps(rows, ensure_ascii=False).replace("\\", "\\\\").replace("`", "\\`")
    return f"var e=JSON.parse(`{text}`);export{{e as default}};"


def test_野手の打撃と走塁を足し守備と位置を読む() -> None:
    [player] = read_players(script(BATTER))
    assert (player.player_id, player.name, player.team) == ("90000001", "灯台 守", "t")
    assert (player.war, player.offense, player.defense, player.pitching) == (2.5, 3.5, -1.0, 0)
    assert (player.appearances, player.innings, player.fip_minus) == (480, 0, None)
    assert player.positions == {"LF"}


def test_投手の回とFIPを読み逆斜線の付いた記号を戻す() -> None:
    [player] = read_players(script(PITCHER))
    assert (player.name, player.team) == ("石灯籠 `光`", "h")
    assert (player.pitching, player.innings, player.fip_minus) == (1.9, 101.3, 82.5)
    assert player.positions == frozenset()


def test_引用符や改行の入った名前も読む() -> None:
    [player] = read_players(script({**BATTER, "nameJ": '"灯台"\n'}))
    assert player.name == '"灯台"\n'


@pytest.mark.parametrize(
    "broken",
    [
        {**BATTER, "team": "架"},
        {**BATTER, "playerID": None},
        {**BATTER, "Stats": {"war": {}, "bat": {}, "pit": {}, "fld": []}},
        {**BATTER, "Stats": {"war": {"WAR": 1.0}, "bat": {"PA": 1}, "fld": [], "pit": {}}},
        {**BATTER, "Stats": {"war": {"WAR": "1.0"}, "bat": {}, "fld": [], "pit": {}}},
        # 合計はあるのに、内訳が空
        {
            **BATTER,
            "Stats": {
                "war": {"WAR": 5, "batWAR": None, "runnWAR": 0, "fldWAR": 0, "pitWAR": None},
                "bat": {"PA": 480.0},
                "fld": [],
                "pit": {},
            },
        },
        {**BATTER, "Stats": {**cast("dict[str, object]", BATTER["Stats"]), "fld": [{"POS": "OF"}]}},
        {**BATTER, "Stats": {**cast("dict[str, object]", BATTER["Stats"]), "fld": [{}]}},
        "選手ではない",
    ],
)
def test_形が違えば埋めずに止まる(broken: object) -> None:
    with pytest.raises(PageError):
        read_players(script(broken))


@pytest.mark.parametrize("text", ["", "JSON.parse(`[`)", "JSON.parse(`[]`)", "JSON.parse(`{}`)"])
def test_選手の一覧がなければ止まる(text: str) -> None:
    with pytest.raises(PageError):
        read_players(text)


def test_トップページから年のファイルまで住所をたどる() -> None:
    html = '<script type="module" src="/assets/index-Ab_1-c.js"></script>'
    bundle = "import(`./2031_1g-Xy-9_z.js`),import(`./2031_2g-Q.js`),import(`./2030_1g-P.js`)"
    assert read_bundle_path(html) == "/assets/index-Ab_1-c.js"
    assert read_players_path(bundle, 2031) == "/assets/2031_1g-Xy-9_z.js"


def test_住所がないか2つあれば止まる() -> None:
    with pytest.raises(PageError, match="0個"):
        read_players_path("", 2031)
    with pytest.raises(PageError, match="2個"):
        read_players_path("./2031_1g-A.js ./2031_1g-B.js", 2031)
