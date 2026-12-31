// 仕様: SCR-archive, PRC-scoring
import { expect, test } from "vitest";

import {
  filterRows,
  groupByDate,
  resultRows,
  resultYears,
  tally,
} from "./results";
import { finishedGames, morningGames, nightGames } from "../data/sample/games";

const games = [...finishedGames("2031-05-02"), ...nightGames("2031-05-03")];
const rows = resultRows(games, 2031);

test("新しい日から並べる", () => {
  expect(groupByDate(rows).map((group) => group.date)).toEqual([
    "2031-05-03",
    "2031-05-02",
  ]);
});

test("試合前の試合は並べない", () => {
  expect(resultRows(morningGames("2031-05-03"), 2031)).toEqual([]);
});

test("中止とノーゲームは、言葉で出して採点の数に入れない", () => {
  const off = rows.filter((row) =>
    ["中止", "ノーゲーム"].includes(row.label ?? ""),
  );
  expect(off.length).toBeGreaterThan(0);
  expect(tally(off)).toEqual({
    counts: { "◎": 0, "○": 0, "×": 0 },
    rate: null,
  });
});

test("日付と球団の両方で絞り込む", () => {
  const found = filterRows(rows, { date: "2031-05-02", team: "t" });
  expect(found.map((row) => row.id)).toEqual(["2031-05-02-db-t-05"]);
});

test("当たる試合がないときは、空の並びになる", () => {
  expect(filterRows(rows, { date: "2031-01-01", team: null })).toEqual([]);
});

test("勝敗の当たりの割合は、◎と○を採点した試合の数で割る", () => {
  const { counts, rate } = tally(rows);
  expect(counts).toEqual({ "◎": 2, "○": 1, "×": 3 });
  expect(rate).toBe(50);
});

test("ほかの年の試合は、別のページに分ける", () => {
  const two = [...games, ...finishedGames("2032-05-02")];
  expect(resultRows(two, 2031)).toHaveLength(12);
  expect(resultRows(two, 2032)).toHaveLength(6);
  const season = { year: 2032, openingDay: "2032-03-28", finishedOn: null };
  expect(resultYears({ games: two, season })).toEqual([2032, 2031]);
});
