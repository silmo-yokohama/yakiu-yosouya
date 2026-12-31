// 仕様: SCR-charts, SCR-game, SCR-preseason
import { expect, test } from "vitest";

import {
  barLength,
  divergingLength,
  figureMax,
  finishShade,
  isHot,
  oddsRows,
} from "./shapes";

test("棒は、いちばん大きい値に比べた長さになり、負の数は長さを持たない", () => {
  expect(barLength(10, 10)).toBe(72);
  expect(barLength(5, 10)).toBe(36);
  expect(barLength(-3, -1)).toBe(0);
});

test("左右にのばす棒は、同じ点数なら同じ長さに見える", () => {
  const all = [4, -4];
  expect(divergingLength(4, all) * 1.7).toBeCloseTo(divergingLength(-4, all));
  expect(divergingLength(0, [0])).toBe(0);
});

test("出やすいスコアに、勝つほうと、AIの予想の行の印を付ける", () => {
  const at = (home: number, visitor: number, percent: number) => ({
    score: { home, visitor },
    percent,
  });
  const rows = oddsRows(
    { home: "db", visitor: "t" },
    {
      odds: [at(3, 2, 6), at(2, 3, 3), at(2, 2, 3)],
      score: { home: 2, visitor: 3 },
    },
  );
  expect(rows.map((row) => [row.winning, row.length, row.ours])).toEqual([
    ["db", 66, false],
    ["t", 33, true],
    [null, 33, false],
  ]);
});

test("割合の大きい升は、濃くして字を白くする", () => {
  expect(finishShade(49).dark).toBe(false);
  expect(finishShade(50).dark).toBe(true);
  expect(finishShade(100).percent).toBe(100);
});

test("直近の打率は、3割5分から赤くする", () => {
  expect(isHot(0.349)).toBe(false);
  expect(isHot(0.35)).toBe(true);
});

test("棒の図は、全部の組を合わせたいちばん大きい値にそろえる", () => {
  const row = (value: number) => ({
    label: "",
    value,
    text: "",
    highlight: false,
  });
  expect(
    figureMax({
      kind: "bars",
      groups: [
        { title: "", rows: [row(2)] },
        { title: "", rows: [row(5)] },
      ],
    }),
  ).toBe(5);
  expect(figureMax({ kind: "bars", groups: [] })).toBe(0);
});
