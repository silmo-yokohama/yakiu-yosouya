// 仕様: SCR-common, SCR-top, PRC-results
import { expect, test } from "vitest";

import {
  addDays,
  answerTime,
  clock,
  daysBetween,
  monthDayWeek,
  phaseOf,
  updateTime,
} from "./dates";

const season = { year: 2031, openingDay: "2031-03-28", finishedOn: null };
const finished = { ...season, finishedOn: "2031-10-05" };

test("トップは、開幕の前の日までが順位予想、開幕の日から毎日の予想", () => {
  expect(phaseOf({ today: "2031-03-27", season, standings: null })).toBe(
    "before",
  );
  expect(phaseOf({ today: "2031-03-28", season, standings: null })).toBe(
    "season",
  );
});

test("公式戦の最後の日は、その日の結果が順位表に入った回から、シーズンのあとになる", () => {
  const today = "2031-10-05";
  const on = (through: string) =>
    phaseOf({ today, season: finished, standings: { through } });
  expect(on("2031-10-04")).toBe("season");
  expect(on("2031-10-05")).toBe("after");
});

test("順位表を止めているときは、最後の日の次の日からシーズンのあとになる", () => {
  const on = (today: string) =>
    phaseOf({ today, season: finished, standings: null });
  expect(on("2031-10-05")).toBe("season");
  expect(on("2031-10-06")).toBe("after");
});

test("試合と違う日に更新したときは、日付も書く", () => {
  expect(updateTime("2031-05-03T22:00", "2031-05-03")).toBe("夜10時");
  expect(updateTime("2031-05-10T22:00", "2031-05-03")).toBe("5月10日の夜10時");
});

test("月をまたいで日数を数える", () => {
  expect(daysBetween("2031-02-27", "2031-03-28")).toBe(29);
  expect(addDays("2031-03-31", 1)).toBe("2031-04-01");
});

test("日付に曜日を付ける", () => {
  expect(monthDayWeek("2031-05-03")).toBe("5月3日（土）");
});

test.each([
  ["2031-05-03T11:00", "朝11時"],
  ["2031-05-03T18:00", "夕方6時"],
  ["2031-05-03T22:00", "夜10時"],
  ["2031-05-03T11:05", "朝11時5分"],
  ["2031-05-04T00:05", "夜0時5分"],
  ["2031-05-04T01:00", "朝1時"],
  ["2031-05-03T12:30", "昼12時30分"],
  ["2031-05-03T13:00", "昼1時"],
  ["2031-05-03T15:59", "昼3時59分"],
  ["2031-05-03T16:00", "夕方4時"],
  ["2031-05-03T19:00", "夜7時"],
])("%s を「%s」と書く", (at, text) => {
  expect(clock(at)).toBe(text);
});

test("デイゲームの答え合わせは夕方6時、ナイターは夜10時", () => {
  expect(answerTime("14:00")).toBe("夕方6時");
  expect(answerTime("15:59")).toBe("夕方6時");
  expect(answerTime("16:00")).toBe("夜10時");
  expect(answerTime("18:00")).toBe("夜10時");
});
