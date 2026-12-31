// 仕様: SCR-top
import { expect, test } from "vitest";

import {
  CHART,
  dayAt,
  dayOfX,
  readingAt,
  savingsAt,
  savingsChart,
  xOfDay,
} from "./savings";
import type { LeagueStandings } from "./site";

const series: LeagueStandings["savings"] = [
  {
    team: "t",
    points: [
      { date: "2031-03-28", value: 1 },
      { date: "2031-03-30", value: 2 },
    ],
  },
  { team: "g", points: [{ date: "2031-03-28", value: -1 }] },
  { team: "db", points: [{ date: "2031-04-01", value: 2 }] },
];

test("なぞった日の貯金は、その日までのいちばん新しい数字にする", () => {
  const points = series[0]?.points ?? [];
  expect(savingsAt(points, "2031-03-27")).toBe(0);
  expect(savingsAt(points, "2031-03-29")).toBe(1);
  expect(savingsAt(points, "2031-04-05")).toBe(2);
});

test("その日の貯金の多い順に読み上げる", () => {
  expect(readingAt(series, "2031-03-28")).toEqual([
    { team: "t", value: 1 },
    { team: "db", value: 0 },
    { team: "g", value: -1 },
  ]);
});

test("横の位置と日付を行き来でき、図の外は端の日になる", () => {
  expect(dayOfX(xOfDay(3, 10), 10)).toBe(3);
  expect(dayOfX(0, 10)).toBe(0);
  expect(dayOfX(999, 10)).toBe(10);
});

test("近い貯金の球団名は、重ならないように離す", () => {
  const { lines } = savingsChart(series, "2031-03-28", "2031-04-01");
  const [first, second] = lines;
  expect(first?.endY).toBe(second?.endY);
  expect((second?.labelY ?? 0) - (first?.labelY ?? 0)).toBeGreaterThanOrEqual(
    21,
  );
});

test("球団名が下にはみ出さない", () => {
  const low = (["t", "g", "db", "c", "s", "d"] as const).map((team) => ({
    team,
    points: [{ date: "2031-03-28", value: -9 }],
  }));
  const { lines } = savingsChart(low, "2031-03-28", "2031-03-28");
  expect(Math.max(...lines.map((line) => line.labelY))).toBeLessThanOrEqual(
    CHART.bottom,
  );
});

test("月の変わり目に、月の名前を出す", () => {
  const chart = savingsChart(series, "2031-03-28", "2031-05-10");
  expect(chart.months.map((month) => month.text)).toEqual(["4月", "5月"]);
});

test("球団名の上をなぞっても、日付は動かない", () => {
  expect(dayAt(0, 10)).toBe(0);
  expect(dayAt(1, 10)).toBeNull();
});

test("いちばん長い球団名の札も、図の幅に収まる", () => {
  const wide = [
    { team: "h" as const, points: [{ date: "2031-03-28", value: 1 }] },
  ];
  const { lines } = savingsChart(wide, "2031-03-28", "2031-03-28");
  const right = Math.max(...lines.map(({ label }) => label.x + label.width));
  expect(right).toBeLessThanOrEqual(CHART.width);
});
