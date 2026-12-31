// 仕様: OVW-promises
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { describe, expect, test } from "vitest";

import { publicProblems, SAMPLE_MARK } from "./public-files";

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

describe("入れないものの見分け方", () => {
  // 検査に自分で引っかからないように、つなげて作る
  const account = ["123456", "789012"].join("");
  const mail = ["someone", "mail.test"].join("@");

  test.each([
    ["キャラの絵", "public/fan.png", "", "絵、集めた記録"],
    ["集めた記録の表", "batch/data/games.CSV", "", "絵、集めた記録"],
    ["集めた記録の JSON", "batch/data/games.json", "[]", "集めた記録は"],
    [
      "取り込んだページの写し",
      "batch/yakiu/sources/page.html",
      "<html></html>",
      "ページの写し",
    ],
    [
      "役割の住所に入ったアカウント番号",
      "infra/main.tf",
      `arn:aws:iam::${account}:role/x`,
      "アカウント番号",
    ],
    [
      "変数に書いたアカウント番号",
      "infra/main.tf",
      `account_id = "${account}"`,
      "アカウント番号",
    ],
    [
      "コンテナの置き場に入ったアカウント番号",
      "infra/main.tf",
      `${account}.dkr.ecr.ap-northeast-1.amazonaws.com`,
      "アカウント番号",
    ],
    ["知らせの宛先", "infra/main.tf", `endpoint = "${mail}"`, "メールアドレス"],
  ])("%sは止める", (_, file, text, reason) => {
    expect(publicProblems(file, text)).toEqual([
      expect.stringContaining(reason),
    ]);
  });

  test.each([
    [
      "架空の見本のページ",
      "batch/yakiu/sources/page.html",
      `<!-- ${SAMPLE_MARK} -->`,
    ],
    ["架空の見本の JSON", "batch/data/games.json", `{"_": "${SAMPLE_MARK}"}`],
    ["線で描いた絵（SVG）", "public/logo.svg", "<svg></svg>"],
    ["見本の住所", "infra/variables.tf", 'example = "alert@example.com"'],
    ["番号のない ARN", "infra/main.tf", "arn:aws:s3:::yakiu-prod-pages/*"],
  ])("%sは通す", (_, file, text) => {
    expect(publicProblems(file, text)).toEqual([]);
  });

  test("見つけた中身を、理由に書き写さない", () => {
    expect(publicProblems("a.md", mail).join()).not.toContain(mail);
  });
});
