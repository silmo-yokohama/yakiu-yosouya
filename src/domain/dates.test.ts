// 仕様: SCR-top, PRC-results
import { expect, test } from "vitest";

import {
  addDays,
  answerTime,
  clock,
  daysBetween,
  monthDayWeek,
  phaseOf,
} from "./dates";

const season = { year: 2031, openingDay: "2031-03-28", finishedOn: null };

test("トップは、開幕の前の日までが順位予想、開幕の日から毎日の予想", () => {
  expect(phaseOf("2031-03-27", season)).toBe("before");
  expect(phaseOf("2031-03-28", season)).toBe("season");
});

test("公式戦の最後の日の次の日から、シーズンのあとになる", () => {
  const finished = { ...season, finishedOn: "2031-10-05" };
  expect(phaseOf("2031-10-05", finished)).toBe("season");
  expect(phaseOf("2031-10-06", finished)).toBe("after");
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
])("%s を「%s」と書く", (at, text) => {
  expect(clock(at)).toBe(text);
});

test("デイゲームの答え合わせは夕方6時、ナイターは夜10時", () => {
  expect(answerTime("14:00")).toBe("夕方6時");
  expect(answerTime("18:00")).toBe("夜10時");
});
