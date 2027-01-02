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
function preview(
  left: number[],
  day = "2031-05-03",
  more = "false",
  seconds = "1200",
) {
  const calls = join(folder, "calls");
  const script = left
    .map((count, index) => `${index + 1}) left=${count} ;;`)
    .join("\n");
  const waits = join(folder, "waits");
  writeFileSync(join(folder, "sudo"), "#!/usr/bin/env bash\n", { mode: 0o755 });
  writeFileSync(
    join(folder, "aws"),
    `#!/usr/bin/env bash
out="\${@: -1}"
grep -o "cli-read-timeout [0-9]*" <<<"$*" >>"${waits}"
case "$*" in
  *yakiu-stg-build*) echo build >>"${calls}"; echo '{}' >"$out"; echo None ;;
  *yakiu-stg-batch*)
    grep -o '{.*}' <<<"$*" >>"${calls}"
    left=${left.at(-1)}
    case "$(grep -c job "${calls}")" in
      ${script}
    esac
    [ "$left" != -2 ] || { echo 'Read timeout on endpoint URL: "https://example.com"' >&2; exit 255; }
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
      env: {
        ...process.env,
        PATH: `${folder}:${process.env.PATH}`,
        LAST_START_SECONDS: seconds,
      },
    },
  );
  const sent = existsSync(calls)
    ? readFileSync(calls, "utf8").trim().split("\n")
    : [];
  const waited = existsSync(waits)
    ? new Set(readFileSync(waits, "utf8").trim().split("\n"))
    : new Set();
  return { status, stdout, sent, waited };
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

it("プログラムが打ち切られるより長く待ち、待ち切れたら種類を出す", () => {
  const { status, stdout, sent, waited } = preview([-2]);
  expect(status).toBe(1);
  expect(stdout.trim()).toBe("yakiu-stg-batch を呼べなかった (ReadTimeout)");
  expect(sent).toEqual([asked(false)]);
  expect(waited).toEqual(new Set(["cli-read-timeout 1860"]));
});

it("いつまでも残るなら、新しい回を始めてよい時間で止まる", () => {
  const { status, stdout, sent } = preview([1], "2031-05-03", "false", "2");
  expect(status).toBe(1);
  expect(stdout).toContain("書き残しがある");
  expect(sent.length).toBeGreaterThan(0);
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

it("待つ長さが、プログラムの上限より長く、ジョブの上限に収まる", () => {
  const number = (file: string, pattern: RegExp) =>
    Number(pattern.exec(readFileSync(file, "utf8"))?.[1]);
  const script = "infra/ci/preview.sh";
  const wait = number(script, /WAIT_SECONDS=(\d+)/);
  const lastStart = number(script, /LAST_START_SECONDS:-(\d+)/);
  const limit = (name: string) =>
    number(
      "infra/programs.tf",
      new RegExp(
        `"aws_lambda_function" "${name}" \\{[^]*?\\n  timeout +=\\s*(\\d+)`,
      ),
    );
  const job = number(".github/workflows/jobs.yml", /timeout-minutes: (\d+)/);
  expect(wait).toBeGreaterThan(limit("batch"));
  expect(lastStart + wait + limit("build")).toBeLessThan(job * 60);
});
