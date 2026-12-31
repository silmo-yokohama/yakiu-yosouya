// 仕様: OVW-promises
import { describe, expect, test } from "vitest";

import { publicProblems, SAMPLE_MARK } from "./public-files";

describe("入れないものの見分け方", () => {
  // 検査に自分で引っかからないように、つなげて作る
  const account = ["123456", "789012"].join("");
  const mail = ["someone", "mail.test"].join("@");
  const embedded = `<svg><image href="${["data:image/png", "base64,AAAA"].join(";")}"/></svg>`;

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
    ["絵の元のファイル", "public/fan.psd", "", "絵、集めた記録"],
    ["固めた控え", "backup.tgz", "", "絵、集めた記録"],
    ["絵を埋め込んだ SVG", "public/fan.svg", embedded, "絵を埋め込まない"],
    [
      "名前の違うフォルダの記録",
      "src/content/games.json",
      "[]",
      "集めた記録は",
    ],
    ["根の記録", "games.json", "[]", "集めた記録は"],
    ["根のフォルダの記録", "data/games.json", "[]", "集めた記録は"],
    ["AWS の側の記録", "infra/data/games.json", "[]", "集めた記録は"],
    ["道具の側の記録", "scripts/games.json", "[]", "集めた記録は"],
    ["文書の側の記録", "docs/games.yaml", "", "集めた記録は"],
    ["根ではない package.json", "src/package.json", "{}", "集めた記録は"],
    ["GitHub に似た所の記録", "src/.github/a.yml", "", "集めた記録は"],
    [
      "public の直下ではない manifest",
      "tests/public/manifest.json",
      "[]",
      "集めた記録は",
    ],
    ["サイトに出る所の記録", "public/games.json", "[]", "集めた記録は"],
    ["config に似た名前の記録", "src/myconfig/a.json", "[]", "集めた記録は"],
    ["画面の側の記録", "src/data/games.json", "[]", "集めた記録は"],
    ["テストの側の記録", "tests/fixtures/games.YML", "", "集めた記録は"],
    ["空のページの写し", "tests/page.htm", "", "ページの写し"],
    ["大文字の拡張子の写し", "tests/page.HTML", "<p></p>", "ページの写し"],
    [
      "日本語で書いたアカウント番号",
      "docs/operations/aws.md",
      `アカウント番号: ${account}`,
      "アカウント番号",
    ],
    [
      "ハイフンで区切ったアカウント番号",
      "docs/operations/aws.md",
      `アカウントは ${account.replace(/(\d{4})(?=\d)/g, "$1-")}`,
      "アカウント番号",
    ],
    [
      "ログインの住所に入ったアカウント番号",
      "README.md",
      `https://${account}.signin.aws.amazon.com/console`,
      "アカウント番号",
    ],
    [
      "権限の JSON に入ったアカウント番号",
      "infra/config/policy.json",
      `{ "AWS": "${account}" }`,
      "アカウント番号",
    ],
    [
      "見本の住所に混ざった本物の宛先",
      "README.md",
      `alert@example.com と ${mail}`,
      "メールアドレス",
    ],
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
    ["空のファイル", "a.md", ""],
    ["ブラウザが読む設定", "public/manifest.json", "{}"],
    ["config に置いた設定", "src/config/characters.json", "{}"],
    ["GitHub の設定", ".github/workflows/ci.yml", "name: CI"],
    ["Claude Code の設定", ".claude/settings.json", "{}"],
    ["根の決まった名前の設定", ".prettierrc.json", "{}"],
    ["11桁の数字", "a.md", `アカウント ${account.slice(1)}`],
    ["13桁の数字", "a.md", `アカウント ${account}0`],
    ["アカウントと書いていない12桁", "a.md", account],
    [
      "GitHub の決まった住所",
      "a.md",
      ["1+silmo", "users.noreply.github.com"].join("@"),
    ],
    ["部品の名簿にある作者の住所", "package-lock.json", mail],
    ["Python の名簿にある作者の住所", "batch/uv.lock", mail],
  ])("%sは通す", (_, file, text) => {
    expect(publicProblems(file, text)).toEqual([]);
  });

  test("名前の似たファイルは、部品の名簿として扱わない", () => {
    expect(publicProblems("docs/package-lock.json.md", mail)).toHaveLength(1);
  });

  test("見つけた中身を、理由に書き写さない", () => {
    expect(publicProblems("a.md", mail).join()).not.toContain(mail);
  });
});
