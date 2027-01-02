// 仕様: SCR-common, SCR-top, SCR-game, PRC-trouble, PRC-scoring
import { expect, test } from "vitest";

import {
  answerName,
  answerNote,
  boardKicker,
  boardOf,
  gameNumber,
  isOverdue,
  markOf,
  markTone,
  stateLabel,
  statusLabel,
  unmarkedLabel,
  verdict,
  viewOf,
  winnerText,
} from "./games";
import type { Game, GameStatus, Prediction, Result, Score } from "./site";

const score = (home: number, visitor: number): Score => ({ home, visitor });

const prediction = (predicted: Score | null): Prediction => ({
  publishedAt: "2031-05-03T11:00",
  score: predicted,
  chance: { home: 50, draw: 5, visitor: 45 },
  expected: null,
  odds: [],
  bigMargin: 30,
  ownOdds: null,
  reversedBy: [],
  swing: null,
  includesLastSeason: false,
  materials: [],
  absences: [],
  sabermetrics: null,
  writing: null,
});
const result = (final: Score): Result => ({
  updatedAt: "2031-05-03T22:00",
  score: final,
  afterSeventh: null,
  lineupHits: null,
  writing: null,
});

const game = (
  status: GameStatus,
  predicted: Score | null | "waiting" = score(3, 2),
  final: Score | null = null,
  date = "2031-05-03",
): Game => ({
  id: `${date}-db-t-01`,
  date,
  startsAt: "18:00",
  park: "見本の球場",
  home: "db",
  visitor: "t",
  status,
  starters: { home: null, visitor: null },
  prediction: predicted === "waiting" ? null : prediction(predicted),
  result: final && result(final),
});

test("予告先発が出ていない試合は、予想を出さず発表待ちにする", () => {
  expect(viewOf(game("scheduled", "waiting"))).toBe("waiting");
  expect(viewOf(game("scheduled"))).toBe("before");
});

test.each<[GameStatus, string]>([
  ["cancelled", "中止"],
  ["no_game", "ノーゲーム"],
])("%s は予想を残して「%s」と付け、採点しない", (status, label) => {
  const off = game(status);
  expect(viewOf(off)).toBe("off");
  expect(statusLabel(off)).toBe(label);
  expect(markOf(off)).toBeNull();
});

test("続きのある試合は、終わるまで採点しない", () => {
  const suspended = game("suspended", score(2, 2), score(2, 2));
  expect(statusLabel(suspended)).toBe("続きあり");
  expect(markOf(suspended)).toBeNull();
});

test("コールドは、そのスコアで採点する", () => {
  expect(markOf(game("called", score(1, 0), score(3, 1)))).toBe("○");
});

test("点数まで一致で◎、勝敗か引き分けの一致で○、ほかは×", () => {
  expect(markOf(game("final", score(3, 2), score(3, 2)))).toBe("◎");
  expect(markOf(game("final", score(3, 2), score(1, 0)))).toBe("○");
  expect(markOf(game("final", score(2, 2), score(4, 4)))).toBe("○");
  expect(markOf(game("final", score(3, 2), score(2, 2)))).toBe("×");
});

test("AIの予想がない日は、終わっても採点しない", () => {
  expect(markOf(game("final", null, score(3, 2)))).toBeNull();
});

test("結果の数字を出せない試合は、採点もしない", () => {
  const withheld = game("final");
  expect(viewOf(withheld)).toBe("withheld");
  expect(markOf(withheld)).toBeNull();
});

const season = { openingDay: "2031-03-28" };
const yesterday = game("final", score(1, 0), score(1, 0), "2031-05-02");
const today = game("scheduled");

test("朝のトップには、今日の試合と前の日の採点を出す", () => {
  const board = boardOf({
    season,
    today: "2031-05-03",
    games: [today, yesterday],
  });
  expect(board.games).toEqual([today]);
  expect(board.previous).toEqual([yesterday]);
});

test("1試合でも終わったら、前の日の採点を外す", () => {
  const done = game("final", score(1, 0), score(0, 1));
  const board = boardOf({
    season,
    today: "2031-05-03",
    games: [yesterday, done, today],
  });
  expect(board.answered).toBe(true);
  expect(board.previous).toEqual([]);
});

test("試合のない日は、前の試合の日の中身のままにする", () => {
  const board = boardOf({
    season,
    today: "2031-05-05",
    games: [yesterday],
  });
  expect(board.date).toBe("2031-05-02");
  expect(board.games).toEqual([yesterday]);
});

test("これからの日の試合は、まだ板に出さない", () => {
  const board = boardOf({
    season,
    today: "2031-05-02",
    games: [yesterday, today],
  });
  expect(board.games).toEqual([yesterday]);
});

test("予想のないまま終わった試合は、結果を出し、採点しない", () => {
  const unpredicted = game("final", "waiting", score(5, 4));
  expect(viewOf(unpredicted)).toBe("after");
  expect(markOf(unpredicted)).toBeNull();
});

test("試合の日が過ぎても結果のない試合を、見分ける", () => {
  expect(isOverdue(game("scheduled"), "2031-05-03")).toBe(false);
  expect(isOverdue(game("scheduled"), "2031-05-04")).toBe(true);
  expect(isOverdue(game("cancelled"), "2031-05-04")).toBe(false);
});

test("ダブルヘッダーは、始まる順に第1試合、第2試合と付ける", () => {
  const first = { ...game("scheduled"), id: "b", startsAt: "13:00" };
  const second = { ...game("scheduled"), id: "a", startsAt: "18:00" };
  const both = [second, first, yesterday];
  expect(both.map((each) => gameNumber(each, both))).toEqual([
    "第2試合",
    "第1試合",
    null,
  ]);
});

test("その日の試合が全部中止なら、前の日の採点を外す", () => {
  const board = boardOf({
    season,
    today: "2031-05-03",
    games: [yesterday, game("cancelled"), game("no_game")],
  });
  expect(board.answered).toBe(true);
  expect(board.previous).toEqual([]);
});

test("前のシーズンの試合は、開幕の日の前の日の採点に出さない", () => {
  const last = game("final", score(1, 0), score(1, 0), "2030-10-05");
  const opening = game("scheduled", score(3, 2), null, "2031-03-28");
  const board = boardOf({
    season,
    today: "2031-03-28",
    games: [last, opening],
  });
  expect(board.games).toEqual([opening]);
  expect(board.previous).toEqual([]);
});

test("採点しない試合に、印の代わりの言葉を付ける", () => {
  const label = (each: Game) => unmarkedLabel(each, "2031-05-04");
  expect(label(game("cancelled"))).toBe("中止");
  expect(label(game("no_game"))).toBe("ノーゲーム");
  expect(label(game("final", "waiting", score(5, 4)))).toBe("採点なし");
  expect(label(game("final"))).toBe("試合終了");
  expect(label(game("called"))).toBe("コールド");
  expect(label(game("scheduled"))).toBe("結果を確認中");
  expect(label(game("final", score(1, 0), score(1, 0)))).toBeNull();
});

test("試合の札の状態は、試合の日を過ぎたら「結果を確認中」に変わる", () => {
  expect(stateLabel(game("scheduled"), "2031-05-03")).toBeNull();
  expect(stateLabel(game("scheduled"), "2031-05-04")).toBe("結果を確認中");
  expect(stateLabel(game("cancelled"), "2031-05-04")).toBe("中止");
});

test("試合前は答え合わせの時刻を書き、終わった試合と発表待ちには書かない", () => {
  const note = (each: Game, today = "2031-05-03") => answerNote(each, today);
  const night = { ...game("scheduled"), startsAt: "18:00" };
  expect(note(night)).toBe("答え合わせは夜10時");
  expect(note(night, "2031-05-04")).toBe("結果を確認中");
  expect(note(game("scheduled", "waiting"))).toBeNull();
  expect(note(game("cancelled"))).toBeNull();
  expect(note(game("final", score(1, 0), score(1, 0)))).toBeNull();
});

test("×だけ色を分け、答え合わせを「言い訳」と呼ぶ", () => {
  const marks = ["◎", "○", "×"] as const;
  expect(marks.map(markTone)).toEqual(["hit", "hit", "miss"]);
  expect(marks.map(answerName)).toEqual(["答え合わせ", "答え合わせ", "言い訳"]);
  expect(answerName(null)).toBe("答え合わせ");
  expect(marks.map(verdict)).toEqual([
    "勝敗もスコアも当たり",
    "勝敗は当たり、スコアは外れ",
    "勝敗もスコアも外れ",
  ]);
});

test("勝ったほうの球団名を書き、同点は引き分けと書く", () => {
  const card = { home: "t", visitor: "g" } as const;
  expect(winnerText(card, score(3, 2))).toBe("阪神の勝ち");
  expect(winnerText(card, score(2, 3))).toBe("巨人の勝ち");
  expect(winnerText(card, score(2, 2))).toBe("引き分け");
});

test("板の見出しは、終わり方か、予想を残しているわけを添える", () => {
  const final = score(1, 0);
  expect(boardKicker(game("scheduled"))).toBe("AIの予想");
  expect(boardKicker(game("final", final, final))).toBe("試合の結果");
  expect(boardKicker(game("called", final, final))).toBe(
    "試合の結果（コールド）",
  );
  expect(boardKicker(game("cancelled"))).toBe("中止。下は試合前の予想");
  expect(boardKicker(game("final"))).toBe("試合終了。下は試合前の予想");
  expect(boardKicker(game("called"))).toBe("コールド。下は試合前の予想");
});
