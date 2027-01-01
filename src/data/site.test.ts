// 仕様: PRC-stop, PRC-trouble
import { expect, test } from "vitest";

import { viewOf } from "../domain/games";
import { SCENES, sampleSite } from "./sample";
import { sceneOf } from "./site";

test("場面を選ばなければ朝の回、知らない名前なら止まる", () => {
  expect(sceneOf(undefined)).toBe("morning");
  expect(sceneOf("night")).toBe("night");
  expect(() => sceneOf("typo")).toThrow("SITE_SCENE");
});

test("見本は、どの場面にも見本の印が付いている", () => {
  expect(SCENES.every((scene) => sampleSite(scene).site.sample)).toBe(true);
});

test("見本の朝と夜で、困ったときの見え方が全部そろう", () => {
  const games = (["morning", "night"] as const).flatMap((scene) => [
    ...sampleSite(scene).site.games,
  ]);
  expect(new Set(games.map(viewOf))).toEqual(
    new Set(["waiting", "before", "after", "off", "suspended"]),
  );
  expect(new Set(games.map((game) => game.status))).toEqual(
    new Set([
      "scheduled",
      "final",
      "called",
      "cancelled",
      "no_game",
      "suspended",
    ]),
  );
  // AI の文がない日と、結果の文だけがない日
  expect(games.some((game) => game.prediction?.writing === null)).toBe(true);
  expect(games.some((game) => game.result?.writing === null)).toBe(true);
});
