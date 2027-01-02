// 仕様: SCR-game, PRC-lineup
import { expect, test } from "vitest";

import { lineupHitsText, lineupOf, lineupRows } from "./lineup";
import type { Batter, Pair, Prediction } from "./site";

const batter = (name: string): Batter => ({
  name,
  hand: null,
  recentAverage: null,
  versusStarter: "対戦なし",
  doubtful: false,
});
const nine = Array.from({ length: 9 }, (_, index) => batter(`見本${index}`));
const predicted = (lineups: readonly (Pair<readonly Batter[]> | null)[]) =>
  ({
    materials: lineups.map((lineup) => ({ lineup })),
  }) as unknown as Prediction;

test("予想スタメンは、材料のどの行にあっても見つける", () => {
  const lineup = { home: nine, visitor: [] };
  expect(lineupOf(predicted([null, lineup]))).toBe(lineup);
});

test("両チームとも予測がなければ、節を出さない", () => {
  expect(lineupOf(null)).toBeNull();
  expect(lineupOf(predicted([null]))).toBeNull();
  expect(lineupOf(predicted([{ home: [], visitor: [] }]))).toBeNull();
});

test("本番と合った人数は、予測した人数を元に出し、予測のないチームは外す", () => {
  const game = { home: "db", visitor: "t" } as const;
  const hits = { home: 7, visitor: 0 };
  expect(
    lineupHitsText(game, { home: nine, visitor: nine.slice(1) }, hits),
  ).toBe("本番でも先発したのは、DeNAが9人中7人、阪神が8人中0人");
  expect(lineupHitsText(game, { home: nine, visitor: [] }, hits)).toBe(
    "本番でも先発したのは、DeNAが9人中7人",
  );
});

test("片方のチームの選手が少なくても、もう片方は全員を並べる", () => {
  expect(lineupRows({ home: [], visitor: nine })).toEqual(
    nine.map((each) => [undefined, each]),
  );
  const rows = lineupRows({ home: nine, visitor: nine.slice(1) });
  expect(rows).toHaveLength(9);
  expect(rows[8]).toEqual([nine[8], undefined]);
});
