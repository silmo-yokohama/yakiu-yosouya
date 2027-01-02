// 仕様: PRC-replay
// 設計: ARC-services
// AWS をまねたコマンドに替えて、残りがなくなるまで続きを頼むかを見る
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

let folder: string;

beforeEach(() => {
  folder = mkdtempSync(join(tmpdir(), "preview-"));
});
afterEach(() => {
  rmSync(folder, { recursive: true });
});

/** left は、回ごとの残り。足りなくなったら、最後の数を返し続ける */
function preview(left: number[], day = "2031-05-03", more = "false") {
  const calls = join(folder, "calls");
  const script = left
    .map((count, index) => `${index + 1}) left=${count} ;;`)
    .join("\n");
  writeFileSync(
    join(folder, "aws"),
    `#!/usr/bin/env bash
out="\${@: -1}"
case "$*" in
  *yakiu-stg-build*) echo build >>"${calls}"; echo '{}' >"$out"; echo None ;;
  *yakiu-stg-batch*)
    grep -o '{.*}' <<<"$*" >>"${calls}"
    left=${left.at(-1)}
    case "$(grep -c job "${calls}")" in
      ${script}
    esac
    [ "$left" -ge 0 ] || { echo '{"errorType":"TimeoutError"}' >"$out"; echo Unhandled; exit 0; }
    echo "{\\"試した日\\": \\"2031-05-03\\", \\"残り\\": $left}" >"$out"
    echo None ;;
  *) exit 1 ;;
esac`,
  );
  chmodSync(join(folder, "aws"), 0o755);
  const { status, stdout } = spawnSync(
    "bash",
    ["infra/ci/preview.sh", "stg", day, more],
    {
      encoding: "utf8",
      env: { ...process.env, PATH: `${folder}:${process.env.PATH}` },
    },
  );
  const sent = existsSync(calls)
    ? readFileSync(calls, "utf8").trim().split("\n")
    : [];
  return { status, stdout, sent };
}
const asked = (more: boolean) =>
  JSON.stringify({ job: "preview", day: "2031-05-03", more });

it("残りがなくなるまで続きを頼み、そのたびにページを組み立てる", () => {
  const { status, sent } = preview([2, 0]);
  expect(status).toBe(0);
  expect(sent).toEqual([asked(false), "build", asked(true), "build"]);
});

it("続きからと頼まれたら、最初の回から消さない", () => {
  expect(preview([0], "2031-05-03", "true").sent).toEqual([
    asked(true),
    "build",
  ]);
});

it("日が空なら、2回目からは1回目に選んだ日の続きを頼む", () => {
  const { status, sent } = preview([1, 0], "");
  expect(status).toBe(0);
  expect(sent[0]).toBe(asked(false).replace("2031-05-03", ""));
  expect(sent[2]).toBe(asked(true));
});

it("途中で止まったら、失敗の種類を出して続きを頼まない", () => {
  const { status, stdout, sent } = preview([2, -1]);
  expect(status).toBe(1);
  expect(stdout).toContain("TimeoutError");
  expect(sent).toEqual([asked(false), "build", asked(true)]);
});

it("いつまでも残るなら、1日分の回数で止まる", () => {
  const { status, sent } = preview([1]);
  expect(status).toBe(1);
  expect(sent.filter((call) => call !== "build")).toHaveLength(14);
});

it.each([
  ["5月3日", "false"],
  ["2031-05-03", "はい"],
  ["", "true"],
])("日か続きの形が違えば頼まない: %s %s", (day, more) => {
  const { status, sent } = preview([0], day, more);
  expect(status).toBe(1);
  expect(sent).toEqual([]);
});
