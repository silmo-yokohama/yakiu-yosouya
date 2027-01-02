// 仕様: PRC-stop
// 設計: ARC-guards
import { expect, test } from "vitest";

import { sampleSite } from "../data/sample";
import { stoppedSources, withoutStopped } from "./stop";
import type { Source, WrittenSite } from "./site";

/** データの中に残っている、その取得元の印の数 */
function remaining(data: unknown, source: Source): number {
  return JSON.stringify(data)
    .split(/"sources":/)
    .slice(1)
    .filter((part) => part.slice(0, part.indexOf("]")).includes(source)).length;
}

const { site } = sampleSite("night");

test("止めていなければ、何も消さない", () => {
  expect(withoutStopped(site, [])).toEqual({ ...site, stopped: [] });
});

test.each<Source>(["npb", "basement"])(
  "%s を止めると、その数字を使ったものが1つも残らない",
  (source) => {
    expect(remaining(site, source)).toBeGreaterThan(0);
    // 順位予想は、開幕のあとのひとことが付いた形で確かめる
    expect(remaining(withoutStopped(site, [source]), source)).toBe(0);
  },
);

test("NPB公式を止めると、結果、順位表、先発の名前が消え、予想のスコアは残る", () => {
  const stopped = withoutStopped(site, ["npb"]);
  expect(stopped.standings).toBeNull();
  expect(stopped.games.every((game) => game.result === null)).toBe(true);
  expect(
    stopped.games.every((g) => !g.starters.home && !g.starters.visitor),
  ).toBe(true);
  expect(stopped.games.map((game) => game.prediction?.score)).toEqual(
    site.games.map((game) => game.prediction?.score),
  );
});

test("BASEMENT だけを止めても、結果と順位表は残る", () => {
  const stopped = withoutStopped(site, ["basement"]);
  expect(stopped.standings).not.toBeNull();
  expect(stopped.games.map((game) => game.result)).toEqual(
    site.games.map((game) => game.result),
  );
});

test("スポーツナビを止めても、ほかは何も変わらず、止めた知らせも出ない", () => {
  expect(withoutStopped(site, ["sportsnavi"])).toEqual(
    withoutStopped(site, []),
  );
  expect(withoutStopped(site, ["npb", "sportsnavi"]).stopped).toEqual(["npb"]);
});

test("材料が欠けたら、並んだ数字と合わない合計を出さない", () => {
  const stopped = withoutStopped(site, ["basement"]);
  expect(stopped.games.every((game) => !game.prediction?.expected)).toBe(true);
});

test("その数字を使っていないファンの文は、止めても残る", () => {
  const stopped = withoutStopped(site, ["npb", "basement"]);
  const fans = stopped.preseason?.leagues.flatMap((each) =>
    each.teams.map((team) => team.fan),
  );
  expect(fans?.every((fan) => fan !== null)).toBe(true);
});

test("スイッチが読めないときと、値がないときは、止まっている側に倒す", () => {
  expect(stoppedSources(null)).toEqual(["npb", "basement", "sportsnavi"]);
  expect(stoppedSources({ npb: true })).toEqual(["basement", "sportsnavi"]);
  expect(
    stoppedSources({ npb: true, basement: true, sportsnavi: true }),
  ).toEqual([]);
});

test("計算と逆にしたわけは、止めた材料だけを外して残す", () => {
  const found = withoutStopped(site, ["basement"]).games.find(
    (game) => game.prediction?.reversedBy.length,
  );
  expect(found?.prediction?.reversedBy).toEqual(["今季の対戦", "最近の勢い"]);
  const stopped = withoutStopped(site, ["npb"]);
  expect(
    stopped.games.flatMap((game) => game.prediction?.reversedBy ?? []),
  ).toEqual([]);
});

test("抜けた選手の項目を足す前に書き出したデータも読める", () => {
  const text = JSON.stringify(site, (key, value: unknown) =>
    key === "absences" ? undefined : value,
  );
  const old = JSON.parse(text) as WrittenSite;
  const found = withoutStopped(old, []).games.flatMap(
    (game) => game.prediction?.absences ?? [],
  );
  expect(found).toEqual([]);
});
