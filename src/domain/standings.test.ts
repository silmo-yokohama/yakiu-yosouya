// 仕様: SCR-preseason, SCR-top
import { expect, test } from "vitest";

import { samplePreseason } from "../data/sample/preseason";
import { sampleStandings } from "../data/sample/league";
import { championHits, exactRanks, rankGaps } from "./standings";

const base = sampleStandings("2031-03-28", 10);
const preseason = samplePreseason("2031-03-15", null);
const order = (codes: readonly string[]) => ({
  ...base,
  leagues: base.leagues.map((each) =>
    each.league === "central"
      ? {
          ...each,
          rows: codes.flatMap((code) =>
            each.rows.filter((row) => row.team === code),
          ),
        }
      : { ...each, rows: [] },
  ),
});

// 見本の予想は DeNA、阪神、巨人、広島、中日、ヤクルトの順
const gaps = rankGaps(preseason, order(["db", "g", "t", "c", "s", "d"]));

test("予想より上なら正、下なら負のずれを出す", () => {
  const up = Object.fromEntries(
    gaps[0]?.rows.map((row) => [row.team, row.up]) ?? [],
  );
  expect(up).toEqual({ db: 0, t: -1, g: 1, c: 0, d: -1, s: 1 });
});

test("順位ぴったりと優勝の当たりを数える", () => {
  expect(exactRanks(gaps)).toBe(2);
  expect(championHits(gaps)).toBe(1);
});

test("順位表を出せないときは、比べない", () => {
  expect(rankGaps(preseason, null)).toEqual([]);
});
