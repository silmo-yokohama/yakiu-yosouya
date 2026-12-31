// 仕様: https://github.com/silmo-yokohama/ai-review/blob/v1/README.md#一覧の書き方
import { readFileSync } from "node:fs";

import { expect, test } from "vitest";

const lines = readFileSync(
  new URL("../.github/ai-review-rules.yml", import.meta.url),
  "utf8",
).split("\n");

// AI レビューの読み手は、YAML の一部だけを読む。読めない書き方が1つあると、一覧の全部が効かなくなる
test("担当と OK の一覧に、AI レビューが読めない折り返しがない", () => {
  expect(lines.filter((line) => /^\s*[[{]/.test(line))).toEqual([]);
});
