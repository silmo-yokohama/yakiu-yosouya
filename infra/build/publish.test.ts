// 仕様: SCR-common
// 設計: ARC-pages
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { afterEach, beforeEach, expect, test } from "vitest";
import { publish, type Bucket } from "./publish.mjs";

const now = new Date("2027-04-02T00:00:00.000Z");
let out: string;
beforeEach(() => {
  out = mkdtempSync(join(tmpdir(), "publish-"));
});
afterEach(() => {
  rmSync(out, { recursive: true });
});

function build(...keys: string[]) {
  for (const key of keys) {
    mkdirSync(dirname(join(out, key)), { recursive: true });
    writeFileSync(join(out, key), key);
  }
}

/** S3 のまね。pages は、一覧が何回かに分かれて返ることを表す */
function fake(pages: string[][], failures = 0) {
  const log: string[] = [];
  const bucket: Bucket = {
    list: async (token) => {
      const at = Number(token ?? 0);
      return {
        files: (pages[at] ?? []).map((key) => ({ key, etag: '"old"' })),
        next: at + 1 < pages.length ? String(at + 1) : undefined,
      };
    },
    read: async () => '{"_astro/old.js":"2027-04-01T12:00:00.000Z"}',
    put: async (key) => log.push(`置く ${key}`),
    remove: async (keys) => {
      log.push(`消す ${keys.join()}`);
      return failures;
    },
  };
  return { bucket, log };
}

test("部品を先に、ページをあとに置き、最後に古いものを消す", async () => {
  build("index.html", "_astro/a.css");
  const { bucket, log } = fake([["old.html"]]);
  expect(await publish(bucket, out, now)).toEqual({
    ファイル: 2,
    置いた: 2,
    消した: 1,
  });
  expect(log).toEqual([
    "置く _astro/a.css",
    "置く index.html",
    "消す old.html",
  ]);
});

test("分かれて返る一覧を、最後まで読む", async () => {
  const { bucket, log } = fake([["a.html"], ["b.html"], ["c.html"]]);
  await publish(bucket, out, now);
  expect(log).toEqual(["消す a.html,b.html,c.html"]);
});

test("1回に消すのは1000個までにする", async () => {
  const keys = Array.from({ length: 1001 }, (_, i) => `${i}.html`);
  const { bucket, log } = fake([keys]);
  await publish(bucket, out, now);
  expect(log.map((line) => line.split(",").length)).toEqual([1000, 1]);
});

test("消せなかったものがあれば、失敗にする", async () => {
  const { bucket } = fake([["old.html"]], 1);
  await expect(publish(bucket, out, now)).rejects.toThrow("1 件を消せなかった");
});

test("覚え書きは、変わった回だけ書く", async () => {
  const same = fake([["_astro/old.js", "retired.json"]]);
  await publish(same.bucket, out, now);
  expect(same.log).toEqual([]);

  const first = fake([["_astro/old.js"]]);
  await publish(first.bucket, out, now);
  expect(first.log).toEqual(["置く retired.json"]);
});
