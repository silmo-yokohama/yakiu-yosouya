# 仕様: PRC-preseason
# 架空の見本。球団の成績、選手、生まれた日は、どれも作り物
import json
from collections.abc import Callable
from datetime import date
from pathlib import Path
from random import Random
from typing import cast

import pytest

from yakiu.domain.preseason_players import FIELD
from yakiu.domain.teams import LEAGUE_OF, League
from yakiu.jobs.preseason import (
    InputError,
    build_players,
    main,
    materials,
    past_leagues,
    read_inputs,
    run_forecast,
    run_trial,
)
from yakiu.sources.basement import PlayerYear

TEAMS = tuple(LEAGUE_OF)
Raw = dict[str, object]


def year_of(player_id: str, team: str, war: float = 1.0, *positions: str) -> PlayerYear:
    return PlayerYear(
        player_id, f"見本{player_id}", team, war, war, 0, 0, 400, 0, None, frozenset(positions)
    )


LAST = [year_of(f"{team}-{spot}", team, 1.0, spot) for team in TEAMS for spot in (*FIELD, "LF")]
# 同じ番号の2行目は、DH に回る控えにする
LAST = [
    year_of(f"{row.player_id}-{index % 9}", row.team, row.war, *row.positions)
    for index, row in enumerate(LAST)
]


def raw(year: int = 2027) -> Raw:
    return {
        "year": year,
        "teams": {
            team: {
                "runs_for": 500 + index,
                "runs_against": 500,
                "last_rank": index % 6 + 1,
                "farm": [[60, 60], [66, 54]],
                "openings": 5,
            }
            for index, team in enumerate(TEAMS)
        },
        "players": [
            {"id": row.player_id, "team": row.team, "pitcher": False, "born": "2000-01-01"}
            for row in LAST
        ],
    }


def text(**changed: object) -> str:
    return json.dumps(raw() | changed)


def players_of(data: Raw) -> list[dict[str, object]]:
    return cast("list[dict[str, object]]", data["players"])


def dice() -> Random:
    return Random(1)  # noqa: S311 秘密には使わない


def test_セリーグだけ2027年からDHの内訳を出す() -> None:
    for year, expected in ((2027, True), (2026, False)):
        inputs = read_inputs(json.dumps(raw(year)))
        players = build_players(inputs, LAST, [])
        central = materials(inputs, players, League.CENTRAL)
        pacific = materials(inputs, players, League.PACIFIC)
        assert all((each.dh is not None) is expected for each in central.values())
        assert all(each.dh is None for each in pacific.values())


def test_二軍の勝敗を勝率に直す() -> None:
    inputs = read_inputs(text())
    found = materials(inputs, build_players(inputs, LAST, []), League.PACIFIC)
    assert found["h"].farm == (0.5, 0.55)


def test_一覧にいない去年の選手は出た選手と見て名前を知らせる() -> None:
    data = raw()
    dropped = str(players_of(data).pop()["id"])
    result = run_forecast(read_inputs(json.dumps(data)), LAST, [], dice)
    assert result["gone"] == [f"{dropped} 見本{dropped}"]


def rows_of(result: dict[str, object]) -> list[dict[str, object]]:
    leagues = cast("list[dict[str, list[dict[str, object]]]]", result["leagues"])
    return [row for each in leagues for row in each["teams"]]


def test_12球団ぶんの数字と去年の順位と空きを返す() -> None:
    data = raw() | {"key_players": {"t": {"id": LAST[0].player_id, "good_war": 2.43}}}
    result = run_forecast(read_inputs(json.dumps(data)), LAST, [], dice)
    rows = rows_of(result)
    assert {row["team"] for row in rows} == set(TEAMS)
    [hanshin] = [row for row in rows if row["team"] == "t"]
    assert (hanshin["lastRank"], hanshin["openings"]) == (1, 5)
    effect = cast("dict[str, object]", hanshin["keyPlayerEffect"])
    # 去年1.0の野手の見込みは0.43
    assert effect["added_wins"] == pytest.approx(2.0)
    assert all(row["keyPlayerEffect"] is None for row in rows if row["team"] != "t")


def test_キーマンがその球団にいなければ止まる() -> None:
    data = text(key_players={"g": {"id": LAST[0].player_id, "good_war": 3}})
    with pytest.raises(InputError, match="キーマン"):
        run_forecast(read_inputs(data), LAST, [], dice)


def test_途中で移って残った選手は残った球団を前の球団と見る() -> None:
    moved = [year_of("m", "t"), year_of("m", "g")]
    entry = {"id": "m", "team": "g", "pitcher": False, "born": "2000-01-01"}
    [player] = build_players(read_inputs(text(players=[entry])), moved, moved)
    assert (player.last_team, player.next_team) == ("g", "g")
    assert player.last
    assert player.last.total == 2.0
    assert player.born == date(2000, 1, 1)


def test_途中で移ってから出た選手は前の年の最後の球団が要る() -> None:
    moved = [year_of("m", "t"), year_of("m", "g")]
    entry = {"id": "m", "team": None, "pitcher": False}
    with pytest.raises(InputError, match="最後の球団"):
        build_players(read_inputs(text(players=[])), moved, [])
    with pytest.raises(InputError, match="最後の球団"):
        build_players(read_inputs(text(players=[entry])), moved, [])
    [player] = build_players(read_inputs(text(players=[entry | {"last_team": "g"}])), moved, [])
    assert (player.last_team, player.next_team) == ("g", None)


def test_前の年に一軍の記録がない選手は一昨年と同じ球団なら残ったと見て知らせる() -> None:
    data = raw()
    players_of(data).append({"id": "rest", "team": "t", "pitcher": True})
    inputs, before = read_inputs(json.dumps(data)), [year_of("rest", "t", 5.0)]
    [player] = [each for each in build_players(inputs, LAST, before) if each.player_id == "rest"]
    assert (player.last_team, player.next_team) == ("t", "t")
    assert run_forecast(inputs, LAST, before, dice)["unseen"] == ["rest 見本rest"]


def test_前の年に一軍の記録がなく球団が変わった選手は前の球団が要る() -> None:
    entry = {"id": "rest", "team": "g", "pitcher": True}
    before = [year_of("rest", "t", 5.0)]
    with pytest.raises(InputError, match="最後の球団"):
        build_players(read_inputs(text(players=[entry])), [], before)
    for given, expected in (("t", "t"), ("outside", None)):
        inputs = read_inputs(text(players=[entry | {"last_team": given}]))
        [player] = build_players(inputs, [], before)
        assert player.last_team == expected


def test_手で書いた前の球団が記録と違えば止まる() -> None:
    entry = {"id": "m", "team": "db", "pitcher": False, "last_team": "g"}
    with pytest.raises(InputError, match="記録と違う"):
        build_players(read_inputs(text(players=[entry])), [year_of("m", "t")], [])


def test_キーマンを足してもほかの割合は動かず足す勝ちが0なら変わらない() -> None:
    key = {"t": {"id": LAST[0].player_id, "good_war": 0.43}}
    before = rows_of(run_forecast(read_inputs(text()), LAST, [], dice))
    after = rows_of(run_forecast(read_inputs(text(key_players=key)), LAST, [], dice))
    assert [row["finish"] for row in before] == [row["finish"] for row in after]
    [hanshin] = [row for row in after if row["team"] == "t"]
    effect = cast("dict[str, tuple[int, int]]", hanshin["keyPlayerEffect"])
    assert effect["top3"][0] == effect["top3"][1]


def test_一覧にいない選手は投げた回が多ければ投手と見る() -> None:
    pitcher = PlayerYear("p", "見本", "t", 1, 0, 0, 1, 3, 20.0, 90, frozenset())
    [player] = build_players(read_inputs(text(players=[])), [pitcher], [])
    assert player.pitcher


def test_来日1年目の守れる位置を選手へ渡す() -> None:
    data = raw()
    _newcomer(data, positions=["LF"])
    players = build_players(read_inputs(json.dumps(data)), LAST, [])
    [new] = [each for each in players if each.player_id == "new"]
    assert new.newcomer
    assert new.positions == {"LF"}


def _without_team(data: Raw) -> None:
    cast("dict[str, object]", data["teams"]).pop("t")


def _without_runs(data: Raw) -> None:
    cast("dict[str, dict[str, object]]", data["teams"])["t"].pop("runs_for")


def _twice(data: Raw) -> None:
    players_of(data).append(players_of(data)[0])


def _unknown_team(data: Raw) -> None:
    players_of(data)[0]["team"] = "zz"


def _outside_next(data: Raw) -> None:
    players_of(data)[0]["team"] = "outside"


def _empty_next(data: Raw) -> None:
    players_of(data)[0]["team"] = ""


def _unknown_key_team(data: Raw) -> None:
    data["key_players"] = {"hanshin": {"id": LAST[0].player_id, "good_war": 3}}


def _flag_in_words(data: Raw) -> None:
    players_of(data)[0]["pitcher"] = "false"


def _without_farm_games(data: Raw) -> None:
    cast("dict[str, dict[str, object]]", data["teams"])["t"]["farm"] = [[0, 0], [1, 1]]


def _newcomer(data: Raw, **changed: object) -> None:
    entry = {"id": "new", "team": "t", "pitcher": False, "newcomer": True}
    players_of(data).append(entry | changed)


def _without_position(data: Raw) -> None:
    _newcomer(data)


def _unknown_position(data: Raw) -> None:
    _newcomer(data, positions=["OF"])


@pytest.mark.parametrize(
    ("spoil", "match"),
    [
        (_without_team, "12球団"),
        (_without_runs, "形"),
        (_twice, "2回"),
        (_unknown_team, "知らない球団"),
        (_outside_next, "知らない球団"),
        (_empty_next, "知らない球団"),
        (_unknown_key_team, "知らない球団"),
        (_flag_in_words, "true か false"),
        (_without_farm_games, "二軍"),
        (_without_position, "守れる位置"),
        (_unknown_position, "守れる位置"),
    ],
)
def test_材料がそろわなければ止まる(spoil: Callable[[Raw], None], match: str) -> None:
    data = raw()
    spoil(data)
    with pytest.raises(InputError, match=match):
        read_inputs(json.dumps(data))


def test_過去の年の順位は勝率の順にする() -> None:
    actual = {team: 0.4 + index / 100 for index, team in enumerate(TEAMS)}
    [central, _] = past_leagues(read_inputs(text(actual=actual)), LAST, [])
    assert central.actual == ["d", "s", "c", "db", "g", "t"]


def test_過去の年の結果がそろわなければ止まる() -> None:
    with pytest.raises(InputError, match="結果"):
        past_leagues(read_inputs(text()), LAST, [])


def test_出入りと年齢の9通りを試す() -> None:
    actual = {team: 0.4 + index / 100 for index, team in enumerate(TEAMS)}
    table = run_trial([(read_inputs(text(actual=actual)), LAST, [])])
    assert len(table) == 9
    assert all(row["leagues"] == 2 and row["teams"] == 12 for row in table)


def test_使い方が違えば使い方を出して終わる(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 2
    assert main(["forecast", "a.json"]) == 2
    assert "材料.json" in capsys.readouterr().err


def test_ファイルを読んで答えを書き出す(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    row = {
        "playerID": "1",
        "team": "神",
        "nameJ": "見本",
        "Stats": {
            "war": {"WAR": 1, "batWAR": 1, "runnWAR": 0, "fldWAR": 0, "pitWAR": None},
            "bat": {"PA": 400},
            "fld": [],
            "pit": {},
        },
    }
    actual = dict.fromkeys(TEAMS, 0.5)
    (tmp_path / "in.json").write_text(json.dumps(raw(2026) | {"players": [], "actual": actual}))
    (tmp_path / "y.js").write_text(f"var e=JSON.parse(`{json.dumps([row])}`)")
    paths = [str(tmp_path / name) for name in ("in.json", "y.js", "y.js")]
    assert main(["trial", *paths]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 9
    assert main(["forecast", *paths]) == 0
    assert set(json.loads(capsys.readouterr().out)) == {"leagues", "unseen", "gone"}
