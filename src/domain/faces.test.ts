// 仕様: SCR-fans
import { expect, test } from "vitest";

import {
  fanFace,
  fanFaceAfter,
  fanFaceBefore,
  preseasonFace,
  seerFace,
} from "./faces";
import type { Face } from "./faces";
import type { Game, Score } from "./site";
import { finishedGames } from "../data/sample/games";

const at = (home: number, visitor: number): Score => ({ home, visitor });

test.each<[string, Score, Face, Face]>([
  ["4点差以上で勝つ予想は炎目、負ける予想はジト目", at(5, 1), "fire", "doubt"],
  ["3点差以内で勝つ予想は笑顔", at(4, 1), "smile", "doubt"],
  ["引き分けの予想は目とじ", at(2, 2), "closed", "closed"],
])("試合前: %s", (_, score, home, visitor) => {
  expect(fanFaceBefore(score, "home")).toBe(home);
  expect(fanFaceBefore(score, "visitor")).toBe(visitor);
});

test.each<[string, Score, Score | null, Face, Face]>([
  ["引き分けはジト目", at(3, 3), null, "doubt", "doubt"],
  ["0点どうしの引き分けもジト目", at(0, 0), null, "doubt", "doubt"],
  ["0点で負けたら、1点差でも白目", at(0, 1), at(0, 0), "blank", "smile"],
  ["7回まで同点で4点差負けなら白目", at(2, 6), at(2, 2), "blank", "fire"],
  ["7回まで勝っていて4点差負けなら白目", at(3, 7), at(3, 1), "blank", "fire"],
  ["7回に負けていて4点差負けなら青ざめ", at(2, 6), at(1, 2), "pale", "fire"],
  ["7回の得点が分からない4点差負けは青ざめ", at(1, 5), null, "pale", "fire"],
  ["7回まで勝っていても3点差負けは泣き顔", at(3, 6), at(3, 1), "cry", "smile"],
])("試合後: %s", (_, score, seventh, home, visitor) => {
  expect(fanFaceAfter(score, seventh, "home")).toBe(home);
  expect(fanFaceAfter(score, seventh, "visitor")).toBe(visitor);
});

test.each<[string, Score, Score | null, Face]>([
  ["点数まで的中は炎目", at(3, 1), at(3, 1), "fire"],
  ["勝敗だけ的中は笑顔", at(3, 1), at(9, 0), "smile"],
  ["引き分けだけ的中も笑顔", at(3, 3), at(1, 1), "smile"],
  ["ずれが2点の外れは泣き顔", at(2, 1), at(1, 2), "cry"],
  ["ずれが3点の外れは怒り", at(2, 1), at(1, 3), "angry"],
  ["仕様書の例（3-1 と 2-5）は、ずれが5点で怒り", at(3, 1), at(2, 5), "angry"],
  ["ずれが6点の外れは白目", at(3, 1), at(1, 5), "blank"],
  ["中止は目とじ", at(3, 1), null, "closed"],
])("予想屋: %s", (_, predicted, result, face) => {
  expect(seerFace(predicted, result)).toBe(face);
});

test.each<[string, number, number | null, Face]>([
  ["3つ上がる予想は炎目", 1, 4, "fire"],
  ["2つ上がる予想は笑顔", 1, 3, "smile"],
  ["同じ順位の予想はジト目", 2, 2, "doubt"],
  ["2つ下がる予想は泣き顔", 3, 1, "cry"],
  ["3つ下がる予想は青ざめ", 4, 1, "pale"],
  ["前の年の順位が出せないときはジト目", 1, null, "doubt"],
])("順位予想: %s", (_, rank, lastRank, face) => {
  expect(preseasonFace(rank, lastRank)).toBe(face);
});

test("続きのある試合は、途中の得点があっても、予想への顔のままにする", () => {
  const [finished] = finishedGames("2031-05-02");
  if (!finished?.result) throw new Error("見本がない");
  const lost = { ...finished.result, score: at(0, 9) };
  const game: Game = { ...finished, result: lost };
  expect(fanFace(game, "home")).toBe("blank");
  expect(fanFace({ ...game, status: "suspended" }, "home")).toBe("smile");
});
