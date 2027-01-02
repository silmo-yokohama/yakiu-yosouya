// 仕様: SCR-common, SCR-game, SCR-charts, PRC-estimate, PRC-lineup
// 有利不利の表、文の分け方、数字の書き方
import { expect, test } from "vitest";

import {
  averageText,
  isWideScore,
  savingsText,
  scoreText,
  signed,
} from "./format";
import { linePoints } from "./line-figure";
import { lineupHitsText, lineupOf, materialBoard } from "./materials";
import type { Batter, Material, Prediction } from "./site";
import { paragraphs, pieces } from "./text";

const material = (
  label: string,
  home: number,
  visitor: number,
  inScore = true,
): Material => ({
  label,
  kind: "adjust",
  inScore,
  runs: { home, visitor },
  lead: "",
  rows: [],
  lineup: null,
  method: "",
  sources: [],
});

test("有利な側と点差を出し、差の大きい順に並べる", () => {
  const { decided } = materialBoard([
    material("小", 0.1, 0),
    material("大", -0.3, 0.1),
  ]);
  expect(
    decided.map((row) => [row.material.label, row.side, row.runs]),
  ).toEqual([
    ["大", "visitor", 0.4],
    ["小", "home", 0.1],
  ]);
  expect(decided.map((row) => row.length)).toEqual([100, 25]);
});

test("差がほとんどない材料は互角に、点数に入れない材料は別に分ける", () => {
  const board = materialBoard([
    material("互角", 0.02, 0),
    material("端の差", 0.03, 0),
    material("相性", 0, 0, false),
  ]);
  expect(board.even.map((row) => row.material.label)).toEqual(["互角"]);
  expect(board.decided.map((row) => row.material.label)).toEqual(["端の差"]);
  expect(board.reference.map((row) => row.material.label)).toEqual(["相性"]);
});

test("材料が1つもなくても落ちない", () => {
  expect(materialBoard([]).decided).toEqual([]);
});

test("*で囲んだ所*だけに印を付け、HTML の形の文もただの文字のまま返す", () => {
  expect(pieces("前*真ん中*<b>後</b>")).toEqual([
    { text: "前", marked: false },
    { text: "真ん中", marked: true },
    { text: "<b>後</b>", marked: false },
  ]);
  expect(pieces("閉じて*いない")).toEqual([
    { text: "閉じて*いない", marked: false },
  ]);
});

test("空の行で段落に分け、改行は残す", () => {
  expect(paragraphs("1行目\n2行目\n\n次の段落\n")).toEqual([
    "1行目\n2行目",
    "次の段落",
  ]);
});

test("符号を付け、四捨五入して0になる数は±にする", () => {
  expect(signed(0.256, 2)).toBe("+0.26");
  expect(signed(-1.2, 1)).toBe("−1.2");
  expect(signed(-0.01, 1)).toBe("±0.0");
  expect(savingsText(0)).toBe("0");
  expect(savingsText(-3)).toBe("−3");
});

test("スコアは、ホームの得点を先に書く", () => {
  expect(scoreText({ home: 3, visitor: 2 })).toBe("3-2");
  expect(scoreText({ home: 0, visitor: 10 })).toBe("0-10");
});

test("打率は、1割台でも3桁で書く", () => {
  expect(averageText(0.312)).toBe(".312");
  expect(averageText(1)).toBe("1.000");
});

test("折れ線は、いちばん大きい値がいちばん上に来る", () => {
  const [first, last] = linePoints([4, 2]);
  expect(first?.y).toBe(38);
  expect(last?.y).toBe(80);
  expect(linePoints([0])[0]?.y).toBe(122);
});

test("負の数が混ざっても、折れ線が図の外に出ない", () => {
  expect(linePoints([1, -5]).map((point) => point.y)).toEqual([38, 122]);
});

test("どちらかが2桁の点なら、字を小さくする", () => {
  expect(isWideScore({ home: 9, visitor: 9 })).toBe(false);
  expect(isWideScore({ home: 10, visitor: 0 })).toBe(true);
  expect(isWideScore({ home: 0, visitor: 10 })).toBe(true);
});

const batter: Batter = {
  name: "見本",
  hand: null,
  recentAverage: null,
  versusStarter: "対戦なし",
  doubtful: false,
};
const predicted = (materials: readonly Material[]) =>
  ({ materials }) as unknown as Prediction;

test("予想スタメンは、材料のどの行にあっても見つける", () => {
  const lineup = { home: [batter], visitor: [] };
  const rows = [material("力", 0, 0), { ...material("先発", 0, 0), lineup }];
  expect(lineupOf(predicted(rows))).toBe(lineup);
});

test("予想スタメンがなければ空にする", () => {
  const empty = {
    ...material("先発", 0, 0),
    lineup: { home: [], visitor: [] },
  };
  expect(lineupOf(null)).toBeNull();
  expect(lineupOf(predicted([material("力", 0, 0)]))).toBeNull();
  expect(lineupOf(predicted([empty]))).toBeNull();
});

test("本番と合った人数は、予測した人数を元に出し、予測のないチームは外す", () => {
  const game = { home: "db", visitor: "t" } as const;
  const hits = { home: 7, visitor: 0 };
  const nine = Array.from({ length: 9 }, () => batter);
  expect(
    lineupHitsText(game, { home: nine, visitor: nine.slice(1) }, hits),
  ).toBe("本番でも先発したのは、DeNAが9人中7人、阪神が8人中0人");
  expect(lineupHitsText(game, { home: nine, visitor: [] }, hits)).toBe(
    "本番でも先発したのは、DeNAが9人中7人",
  );
});
