// 設計: ARC-layers, ARC-guards
// Astro の側の層の向きと、表示の決まりの層が外とやりとりしないことの検査。
// Python の側は batch/tests/test_layers.py にある
import { globSync, readFileSync } from "node:fs";
import { posix } from "node:path";
import { fileURLToPath } from "node:url";

import { expect, test } from "vitest";

const root = fileURLToPath(new URL("../src/", import.meta.url));

/** 設計書の ARC-layers の表。層を足すときは、設計書と一緒に足す */
const ALLOWED: Record<string, readonly string[]> = {
  domain: [],
  data: ["domain"],
  components: ["domain"],
  pages: ["domain", "data", "components"],
};
/** 層の外に置いてよいファイル */
const OUTSIDE = ["env.d.ts"];
/** 表示の決まりの層で使わない、時刻、乱数、外とのやりとり */
const IMPURE =
  /\bnew Date\(\s*\)|\bDate\.now\b|\bMath\.random\b|\bfetch\(|\bprocess\b|\bimport\.meta\b|\b(document|window|localStorage)\./;
/** 外から来た文を HTML として差し込む書き方（ARC-guards） */
const RAW_HTML =
  /\bset:html\b|\bv-html\b|\b(inner|outer)HTML\b|\binsertAdjacentHTML\b/;

const IMPORT =
  /(?:\bfrom\s*|\bimport\s*\(\s*|\bimport\s+)(["'])(?<path>[^"']+)\1/g;

/** そのファイルが、使ってはいけないものを使っている所を返す */
function problems(file: string, source: string): string[] {
  const layer = file.split("/")[0] ?? "";
  const allowed = ALLOWED[layer];
  if (!allowed) return [`層の一覧にないフォルダ ${layer}`];
  const found: string[] = [];
  for (const { groups } of source.matchAll(IMPORT)) {
    const path = groups?.["path"] ?? "";
    if (!path.startsWith(".")) {
      if (layer === "domain") found.push(`domain から ${path} は使わない`);
      continue;
    }
    const target =
      posix.normalize(posix.join(posix.dirname(file), path)).split("/")[0] ??
      "";
    if (target !== layer && !allowed.includes(target))
      found.push(`${layer} から ${target} は使わない`);
  }
  if (layer === "domain" && IMPURE.test(source))
    found.push("domain から、時刻、乱数、外とのやりとりは使わない");
  if (RAW_HTML.test(source)) found.push("HTML として差し込まない");
  return found;
}

const files = globSync("**/*.{ts,astro,vue}", { cwd: root })
  .map((file) => file.replaceAll("\\", "/"))
  .filter((file) => !file.endsWith(".test.ts") && !OUTSIDE.includes(file));

test("どの層も、決めた向きだけに使う", () => {
  const found = files.flatMap((file) =>
    problems(file, readFileSync(root + file, "utf8")).map(
      (why) => `${file}: ${why}`,
    ),
  );
  expect(found).toEqual([]);
});

test.each(Object.keys(ALLOWED))(
  "%s の層のファイルを、1つ以上見ている",
  (layer) => {
    expect(files.some((file) => file.startsWith(`${layer}/`))).toBe(true);
  },
);

test("許していない向きは、1つ残らず止まる", () => {
  const layers = Object.keys(ALLOWED);
  for (const layer of layers)
    for (const target of layers) {
      const usable = layer === target || ALLOWED[layer]?.includes(target);
      expect(
        problems(`${layer}/a/x.ts`, `import x from "../../${target}/y";`),
      ).toEqual(usable ? [] : [`${layer} から ${target} は使わない`]);
    }
});

test.each([
  ['import "../data/x";', "domain から data は使わない"],
  ['export { x } from "../data/x";', "domain から data は使わない"],
  ['const x = await import("../data/x");', "domain から data は使わない"],
  ['import { ref } from "vue";', "domain から vue は使わない"],
  [
    "const now = new Date();",
    "domain から、時刻、乱数、外とのやりとりは使わない",
  ],
  ["Math.random();", "domain から、時刻、乱数、外とのやりとりは使わない"],
])("表示の決まりの層の %s は止まる", (source, why) => {
  expect(problems("domain/x.ts", source)).toEqual([why]);
});

test("日付を渡して作る Date は使える", () => {
  expect(problems("domain/x.ts", 'new Date("2031-05-03");')).toEqual([]);
});

test.each(["<p set:html={x} />", '<p v-html="x" />', "el.innerHTML = x;"])(
  "%s は止まる",
  (source) => {
    expect(problems("components/x.vue", source)).toEqual([
      "HTML として差し込まない",
    ]);
  },
);

test("一覧にない層は止まる", () => {
  expect(problems("utils/x.ts", "")).toEqual(["層の一覧にないフォルダ utils"]);
});
