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
import { addressesOf, PLACED } from "../../src/domain/pictures";
import { headersOf } from "../build/upload.mjs";

/** 絵ではない、頭だけが webp の形の架空の見本 */
const WEBP = Buffer.from("RIFF0000WEBPsample").toString("base64");
const NAMES = addressesOf(PLACED).map((address) =>
  address.replace(/^\/pictures\/(.+)\.webp$/, "$1"),
);
let folder: string;

beforeEach(() => {
  folder = mkdtempSync(join(tmpdir(), "pictures-"));
});
afterEach(() => {
  rmSync(folder, { recursive: true });
});

/** refuse は、AWS をまねたコマンドが断る頼み方（bash の case の形） */
function put(pictures: unknown, refuse = "なし") {
  const calls = join(folder, "calls");
  const event = join(folder, "event.json");
  const text =
    typeof pictures === "string" ? pictures : JSON.stringify(pictures);
  writeFileSync(event, JSON.stringify({ inputs: { pictures: text } }));
  writeFileSync(
    join(folder, "aws"),
    `#!/usr/bin/env bash
case "$*" in
  ${refuse}) echo "An error occurred (AccessDeniedException): arn:aws:x" >&2; exit 1 ;;
  "lambda get-function-configuration --function-name yakiu-stg-build "*Variables.SITE_BUCKET*) echo site-bucket ;;
  "s3 cp "*) echo "$*" >>"${calls}" ;;
  *) exit 1 ;;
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
  expect(sent[0]).toContain(
    `--cache-control ${headersOf("pictures/x.svg").CacheControl}`,
  );
  expect(log).toBe("置いた絵: 2枚\n");
});

it("置いてよい名前は、一覧にある素材の絵と同じ", () => {
  const script = readFileSync("infra/ci/put-pictures.sh", "utf8");
  const allowed = /^ALLOWED="([^"]+)"/m.exec(script)?.[1] ?? "";
  expect(allowed.split(/[\s\\]+/).sort()).toEqual([...NAMES].sort());
});

it("一覧にある素材の絵を、全部受け取る", () => {
  const { status, sent } = put(
    Object.fromEntries(NAMES.map((name) => [name, WEBP])),
  );
  expect(status).toBe(0);
  expect(sent).toHaveLength(NAMES.length);
});

it.each([
  ["置く先を読む", "lambda*", 0],
  ["2枚目を置く", "*face-smile*", 1],
])(
  "%sのを断られたら、そこで止まり、記録には失敗の種類だけを出す",
  (_, refuse, count) => {
    const { status, log, sent } = put(
      { "face-angry": WEBP, "face-smile": WEBP, hood: WEBP },
      refuse,
    );
    expect(status).toBe(1);
    expect(log).toContain("(AccessDeniedException)");
    expect(log).not.toContain("arn:");
    expect(sent).toHaveLength(count);
  },
);

it.each([
  ["名前がほかの置き場を指す", { "../index": WEBP }],
  ["名前に改行が混ざる", { "hood\n": WEBP }],
  ["決めていない名前", { logo: WEBP }],
  ["打ち間違えた名前", { "face-smlie": WEBP }],
  ["途中で終わる名前", { "face-": WEBP }],
  ["大文字の名前", { "cap-DB": WEBP }],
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
  expect(text).not.toMatch(
    /\$\{\{[^}]*(inputs\s*(\.\s*pictures|\[)|github\.event\b|tojson)/i,
  );
});
