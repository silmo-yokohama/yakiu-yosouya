// 仕様: SCR-fans
// 設計: ARC-pages, ARC-guards
// AWS をまねたコマンドに替えて、渡した絵の確かめと、公開の記録に出るものを見る
import { spawnSync } from "node:child_process";
import {
  chmodSync,
  existsSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, expect, it } from "vitest";
import { PLACED } from "../../src/domain/pictures";

/** 絵ではない、頭だけが webp の形の架空の見本 */
const WEBP = Buffer.from("RIFF0000WEBPsample").toString("base64");
let folder: string;

beforeEach(() => {
  folder = mkdtempSync(join(tmpdir(), "pictures-"));
});
afterEach(() => {
  rmSync(folder, { recursive: true });
});

function put(pictures: unknown) {
  const calls = join(folder, "calls");
  const event = join(folder, "event.json");
  const text =
    typeof pictures === "string" ? pictures : JSON.stringify(pictures);
  writeFileSync(event, JSON.stringify({ inputs: { pictures: text } }));
  writeFileSync(
    join(folder, "aws"),
    `#!/usr/bin/env bash
case "$*" in
  "lambda get-function-configuration"*) echo site-bucket ;;
  *) echo "$*" >>"${calls}" ;;
esac`,
  );
  chmodSync(join(folder, "aws"), 0o755);
  const { status, stdout, stderr } = spawnSync(
    "bash",
    ["infra/ci/put-pictures.sh", "stg"],
    {
      encoding: "utf8",
      env: {
        ...process.env,
        PATH: `${folder}:${process.env.PATH}`,
        GITHUB_EVENT_PATH: event,
      },
    },
  );
  const sent = existsSync(calls)
    ? readFileSync(calls, "utf8").trim().split("\n")
    : [];
  return { status, log: stdout + stderr, sent };
}

it("絵を、種類と手元に残してよい長さを付けて pictures/ に置く", () => {
  const { status, log, sent } = put({ "face-smile": WEBP, hood: WEBP });
  expect(status).toBe(0);
  expect(sent).toHaveLength(2);
  expect(sent[0]).toMatch(/ s3:\/\/site-bucket\/pictures\/face-smile\.webp /);
  expect(sent[0]).toContain("--content-type image/webp");
  expect(sent[0]).toContain("--cache-control public, max-age=60");
  expect(log).toBe("置いた絵: 2枚\n");
});

it("一覧にある素材の絵を、全部受け取る", () => {
  const names = [
    ...Object.values(PLACED.faces),
    ...Object.values(PLACED.caps),
    ...Object.values(PLACED.front),
    PLACED.seer,
    PLACED.seerHood,
  ].map((address) => address.replace(/^\/pictures\/(.+)\.webp$/, "$1"));
  const { status, sent } = put(
    Object.fromEntries(names.map((name) => [name, WEBP])),
  );
  expect(status).toBe(0);
  expect(sent).toHaveLength(23);
});

it.each([
  ["名前がほかの置き場を指す", { "../index": WEBP }],
  ["名前に改行が混ざる", { "hood\n": WEBP }],
  ["決めていない名前", { logo: WEBP }],
  ["webp ではない", { hood: WEBP, seer: btoa("<svg></svg>") }],
  ["base64 ではない", { hood: "？" }],
  ["JSON が2つ並ぶ", `{"../index":"${WEBP}"} {"hood":"${WEBP}"}`],
  ["空", ""],
  ["組が1つもない", {}],
  ["JSON ではない", "{"],
])("%s なら、1枚も置かずに失敗にする", (_, pictures) => {
  const { status, sent } = put(pictures);
  expect(status).toBe(1);
  expect(sent).toEqual([]);
});

it("jobs.yml は、絵の中身を式で差し込まない", () => {
  const text = readFileSync(".github/workflows/jobs.yml", "utf8");
  expect(text).toContain("put-pictures.sh");
  expect(text).not.toMatch(/\$\{\{[^}]*(inputs\.pictures|toJSON)/);
});
