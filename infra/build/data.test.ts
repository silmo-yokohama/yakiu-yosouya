// 仕様: PRC-trouble, PRC-notes
// 設計: ARC-services, ARC-pages, ARC-notes
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterAll, expect, test } from "vitest";

import { takeData, takeRoutine } from "./data.mjs";

const folder = mkdtempSync(join(tmpdir(), "yakiu-data-"));
afterAll(() => {
  rmSync(folder, { recursive: true });
});

const fail = (name: string) => () =>
  Promise.reject(Object.assign(new Error("見本"), { name }));

/** 置いてあるものだけを返す置き場 */
const shelf = (files: Record<string, string>) => (name: string) =>
  name in files ? Promise.resolve(files[name]) : fail("NoSuchKey")();
const site = '{"site":1,"switches":{"npb":true}}';

test("取ったデータを置き、その場所を返す", async () => {
  const file = await takeData(shelf({ "site.json": site }), folder);
  expect(readFileSync(file, "utf8")).toBe(site);
});

test("あとから切ったスイッチは、書き出し済みのデータにも当たる", async () => {
  const off = { "site.json": site, "switches.json": '{"npb":false}' };
  const file = await takeData(shelf(off), folder);
  expect(JSON.parse(readFileSync(file, "utf8"))).toEqual({
    site: 1,
    switches: { npb: false },
  });
});

test("中身が変われば場所も変わり、前の分は残らない", async () => {
  const first = await takeData(shelf({ "site.json": site }), folder);
  const second = await takeData(shelf({ "site.json": '{"site":2}' }), folder);
  expect(second).not.toBe(first);
  expect(existsSync(first)).toBe(false);
});

test("空にしたデータは、見本に戻す", async () => {
  expect(await takeData(shelf({ "site.json": "" }), folder)).toBe("");
});

test("データがまだないときと、置き場が決まっていないときは空を返す", async () => {
  expect(await takeData(fail("NoSuchKey"), folder)).toBe("");
  expect(await takeData(() => Promise.resolve(null), folder)).toBe("");
});

test("権限がないときは、見本で隠さずに止まる", async () => {
  await expect(takeData(fail("AccessDenied"), folder)).rejects.toThrow("見本");
});

test("予定タスクが読むファイルを、ページと一緒に置く", async () => {
  const out = join(folder, "dist");
  await takeRoutine(shelf({ "routine.json": '{"date":1}' }), out);
  expect(readFileSync(join(out, "routine/request.json"), "utf8")).toBe(
    '{"date":1}',
  );
});

test("予定タスクに頼むことがなければ、ファイルを置かない", async () => {
  const out = join(folder, "empty");
  await takeRoutine(shelf({ "routine.json": "" }), out);
  await takeRoutine(fail("NoSuchKey"), out);
  expect(existsSync(out)).toBe(false);
});
