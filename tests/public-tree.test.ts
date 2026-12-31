// 仕様: OVW-promises
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { expect, test } from "vitest";

import { publicProblems } from "../scripts/public-files";

const root = fileURLToPath(new URL("..", import.meta.url));

test("公開リポジトリに入れないと決めたものが、1つもない", () => {
  const files = execFileSync("git", ["ls-files", "-z"], {
    cwd: root,
    encoding: "utf8",
  })
    .split("\0")
    .filter((file) => file !== "" && existsSync(root + file));
  expect(files).toContain("package.json");
  const found = files.flatMap((file) =>
    publicProblems(file, readFileSync(root + file, "utf8")).map(
      (why) => `${file}: ${why}`,
    ),
  );
  expect(found).toEqual([]);
});
