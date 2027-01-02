// 仕様: PRC-stop, PRC-trouble
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test, vi } from "vitest";

import { viewOf } from "../domain/games";
import type { Figure } from "../domain/site";
import { SCENES, sampleSite } from "./sample";
import { loadSite, sceneOf } from "./site";
import written from "./sample/written.json";

test("場面を選ばなければ朝の回、知らない名前なら止まる", () => {
  expect(sceneOf(undefined)).toBe("morning");
  expect(sceneOf("night")).toBe("night");
  expect(() => sceneOf("typo")).toThrow("SITE_SCENE");
});

test("見本は、どの場面にも見本の印が付いている", () => {
  expect(SCENES.every((scene) => sampleSite(scene).site.notice)).toBe(true);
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

test("続けて組み立てても、場所が変われば新しいデータを読む", () => {
  const folder = mkdtempSync(join(tmpdir(), "yakiu-site-"));
  const notices = ["1回目", "2回目"].map((notice) => {
    const file = join(folder, `${notice}.json`);
    const data = sampleSite("morning");
    writeFileSync(
      file,
      JSON.stringify({ ...data, site: { ...data.site, notice } }),
    );
    vi.stubEnv("SITE_DATA", file);
    return loadSite().notice;
  });
  vi.unstubAllEnvs();
  rmSync(folder, { recursive: true });
  expect(notices).toEqual(["1回目", "2回目"]);
});

/** 値の代わりに、項目の名前だけを残す。並びは、中身の全部を重ねる */
function shape(values: readonly unknown[]): unknown {
  const found = values.filter((value) => value !== null);
  if (found.some(Array.isArray)) return [shape(found.flat())];
  const items = found.filter((value) => typeof value === "object");
  if (items.length === 0) return found.length > 0 ? "値" : "空";
  const names = new Set(items.flatMap((item) => Object.keys(item as object)));
  return Object.fromEntries(
    [...names]
      .sort()
      .map((name) => [
        name,
        shape(items.map((item) => (item as Record<string, unknown>)[name])),
      ]),
  );
}

/** python にある項目が、画面の形にも全部あるか。外れた項目の場所を返す */
function strays(python: unknown, screen: unknown, place = ""): string[] {
  if (python === "空" || python === "値") return [];
  if (typeof screen !== "object" || screen === null) return [place];
  return Object.entries(python as object).flatMap(([name, value]) =>
    name in screen
      ? strays(
          value,
          (screen as Record<string, unknown>)[name],
          `${place}.${name}`,
        )
      : [`${place}.${name}`],
  );
}

test("Python が書き出すデータは、画面が読む形と同じ項目を持つ", () => {
  // 勝敗の図は見本のページにないので、形だけを足す
  const figure = {
    kind: "record",
    title: "勝敗",
    rows: [{ label: "見本", wins: 3, losses: 2, draws: 1 }],
  } satisfies Figure;
  const screen = shape([
    sampleSite("night"),
    sampleSite("morning"),
    {
      site: {
        games: [{ prediction: { writing: { sections: [{ figure }] } } }],
      },
    },
  ]);
  const python = shape([written]);
  expect(strays(python, screen)).toEqual([]);
  // 棒の図、BASEMENT の指標、順位予想、材料の比べる表は、まだ書き出していない
  const missing = strays(screen, python).filter(
    (place) =>
      !/figure|sabermetrics|preseason|swing|materials\.0\.rows/.test(place),
  );
  expect(missing).toEqual([]);
});
