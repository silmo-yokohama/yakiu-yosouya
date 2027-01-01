// 仕様: SCR-archive, PRC-scoring
import { expect, test } from "vitest";

import {
  filterRows,
  groupByDate,
  reasonLines,
  resultRows,
  resultYears,
  tally,
} from "./results";
import type { ResultRow } from "./results";
import { finishedGames, morningGames, nightGames } from "../data/sample/games";

const today = "2031-05-03";
const games = [...finishedGames("2031-05-02"), ...nightGames("2031-05-03")];
const rows = resultRows({ games, today }, 2031);

test("新しい日から並べる", () => {
  expect(groupByDate(rows).map((group) => group.date)).toEqual([
    "2031-05-03",
    "2031-05-02",
  ]);
});

test("試合前の試合は並べない", () => {
  expect(
    resultRows({ games: morningGames("2031-05-03"), today }, 2031),
  ).toEqual([]);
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

const row = (mark: ResultRow["mark"]): ResultRow => ({
  id: "",
  date: "2031-05-03",
  home: "db",
  visitor: "t",
  number: null,
  mark,
  label: null,
  predicted: null,
  result: null,
});

test("的中率は、◎と○の数を、採点した試合の数で割って四捨五入する", () => {
  const { counts, rate } = tally((["◎", "○", "×", null] as const).map(row));
  expect(counts).toEqual({ "◎": 1, "○": 1, "×": 1 });
  expect(rate).toBe(67);
});

test("採点しない試合は、印の代わりの言葉を出し、的中率に入れない", () => {
  const unmarked = rows.filter((each) => each.mark === null);
  expect(new Set(unmarked.map((each) => each.label))).toEqual(
    new Set(["中止", "ノーゲーム", "採点なし", "続きあり"]),
  );
  expect(tally(unmarked).rate).toBeNull();
});

test("行を開いたときの理由は、見出しと説明を1行にする", () => {
  const [first] = games;
  if (!first) throw new Error("見本がない");
  expect(reasonLines(first)[0]).toBe(
    "灯台が3試合で自責1。相手の得点は、普段より0.38点減ると見た",
  );
  expect(reasonLines({ ...first, prediction: null })).toEqual([]);
});

test("ほかの年の試合は、別のページに分ける", () => {
  const two = [...games, ...finishedGames("2032-05-02")];
  expect(resultRows({ games: two, today }, 2031)).toHaveLength(12);
  expect(resultRows({ games: two, today }, 2032)).toHaveLength(6);
  const season = { year: 2032, openingDay: "2032-03-28", finishedOn: null };
  expect(resultYears({ games: two, season })).toEqual([2032, 2031]);
});
