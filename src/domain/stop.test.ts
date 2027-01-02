// 仕様: PRC-stop, SCR-game
// 設計: ARC-guards
import { expect, test } from "vitest";

import { sampleSite } from "../data/sample";
import { stoppedSources, withoutStopped } from "./stop";
import type { Site, Source, WrittenSite } from "./site";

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

test.each<Source>(["npb", "basement", "sportsnavi"])(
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

test("スポーツナビを止めると、おまけの一言だけが消え、止めた知らせは出ない", () => {
  const extras = (found: Site) =>
    found.games.filter((game) => game.result?.writing?.extra).length;
  const whole = withoutStopped(site, []);
  const stopped = withoutStopped(site, ["sportsnavi"]);
  expect(extras(whole)).toBeGreaterThan(0);
  expect(extras(stopped)).toBe(0);
  const rest = (found: Site) =>
    JSON.stringify(found, (key, value: unknown) =>
      key === "extra" ? undefined : value,
    );
  expect(rest(stopped)).toBe(rest(whole));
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

test("NPB を止めて文が消えても、報道から調べた因縁は残す", () => {
  const stories = (data: Pick<Site, "games">) =>
    data.games.flatMap((game) => game.prediction?.writing?.stories ?? []);
  expect(stories(site).length).toBeGreaterThan(0);
  expect(stories(withoutStopped(site, ["npb"]))).toEqual(stories(site));
});

test("使った因縁の項目を足す前に書き出したデータも読める", () => {
  const text = JSON.stringify(site, (key, value: unknown) =>
    key === "stories" ? undefined : value,
  );
  const old = JSON.parse(text) as WrittenSite;
  const found = withoutStopped(old, []).games.flatMap((game) =>
    game.prediction?.writing ? [game.prediction.writing.stories] : [],
  );
  expect(found.length).toBeGreaterThan(0);
  expect(found.flat()).toEqual([]);
});

test("おまけの一言を足す前に書き出したデータも読める", () => {
  const text = JSON.stringify(site, (key, value: unknown) =>
    key === "extra" ? undefined : value,
  );
  const old = JSON.parse(text) as WrittenSite;
  const found = withoutStopped(old, []).games.flatMap((game) =>
    game.result?.writing ? [game.result.writing.extra] : [],
  );
  expect(found.length).toBeGreaterThan(0);
  expect(found.every((extra) => extra === null)).toBe(true);
});
