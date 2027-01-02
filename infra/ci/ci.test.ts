// 設計: ARC-guards
// AWS と Terraform をまねたコマンドに替えて、当てる手順の判断と、公開の記録に出るものを確かめる
import { spawnSync } from "node:child_process";
import {
  chmodSync,
  existsSync,
  mkdtempSync,
  readdirSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it, test } from "vitest";

const WAF = "aws_wafv2_web_acl.site";
const PLAN = "aws_pricingplanmanager_subscription.site";
// 架空の番号。そのまま書くと、入れないものの検査に当たるので、組み立てる
const NUMBER = "1234".repeat(3);
let folder: string;

function command(name: string, script: string) {
  const file = join(folder, name);
  writeFileSync(file, `#!/usr/bin/env bash\n${script}`);
  chmodSync(file, 0o755);
}
/** infra/ci のスクリプトを、まねたコマンドで動かす */
function run(script: string, args: string[], env: Record<string, string> = {}) {
  const { status, stdout, stderr } = spawnSync(
    "bash",
    [`infra/ci/${script}`, ...args],
    {
      encoding: "utf8",
      env: {
        ...process.env,
        ...env,
        PATH: `${folder}:${process.env.PATH}`,
      },
    },
  );
  return { status, stdout, stderr };
}
beforeEach(() => {
  folder = mkdtempSync(join(tmpdir(), "ci-"));
});
afterEach(() => {
  rmSync(folder, { recursive: true });
});

/** state は今ある物。fail は、何回目の当てる操作が失敗するか */
function apply(
  options: {
    mode?: string;
    action?: string;
    state?: string[];
    fail?: number;
    using?: string;
    approved?: string;
  } = {},
) {
  const { mode = "apply", action = "create", state, fail = 0 } = options;
  // 今ある物。ふだんは、作る物と同じサービスをもう使っている
  const { using = "aws_dsql_cluster", approved = "false" } = options;
  const output = join(folder, "output");
  writeFileSync(output, "");
  command(
    "aws",
    `case "$*" in
  "s3 cp"*) echo "$*" >>"${folder}/marks"; cat >/dev/null ;;
  *Environment*) echo bucket ;;
  *) echo 1000 ;;
esac`,
  );
  command(
    "terraform",
    `echo "$*" >>"${folder}/log"
case "$1 $2" in
  "show -json") echo '{"resource_changes":[{"address":"a.b","type":"aws_dsql_cluster","change":{"actions":["${action}"],"after":{}}}],"prior_state":{"values":{"root_module":{"resources":[{"type":"${using}","mode":"managed"}]}}}}' ;;
  "state list") ${state ? `printf '%s\\n' ${state.map((x) => `'${x}'`).join(" ")}` : "exit 1"} ;;
  apply*) if [ "$(grep -c ^apply "${folder}/log")" = ${fail} ]; then printf '%s\\n' 'Error: x' 'api error A: arn:aws:iam::${NUMBER}:role/x ${NUMBER}'; exit 1; fi; echo "a.b: Creation complete" ;;
esac`,
  );
  const { status, stdout } = run("apply.sh", ["stg", mode], {
    TF_STATE_BUCKET: "example",
    AWS_REGION: "example",
    APPROVED: approved,
    GITHUB_OUTPUT: output,
  });
  const asked = readFileSync(output, "utf8") === "ask=true\n";
  const did = readFileSync(join(folder, "log"), "utf8")
    .split("\n")
    .filter((line) => /^(plan|apply)/.test(line))
    .map((line) =>
      line
        .replace(/-no-color|-out=\S+|\S+\.tfplan/g, "")
        .trim()
        .replace(/\s+/g, " "),
    );
  const marked = existsSync(join(folder, "marks"));
  return { status, stdout, did, asked, marked };
}

describe("apply.sh", () => {
  it("確かめが通れば当てて、当て終えた印を置く", () => {
    expect(apply()).toMatchObject({
      status: 0,
      did: ["plan", "apply"],
      marked: true,
    });
  });

  it("戻せない物を消す変更は、当てずに止まる", () => {
    expect(apply({ action: "delete", state: [WAF, PLAN] })).toMatchObject({
      status: 1,
      did: ["plan"],
    });
  });

  it.each([
    ["もう使っているサービスなら、承認を求めない", "aws_dsql_cluster", false],
    ["新しいサービスなら、承認を求める", "aws_s3_bucket", true],
  ])("見るだけのときは何も当てず、%s", (_, using, asked) => {
    expect(apply({ mode: "look", using })).toMatchObject({
      status: 0,
      did: ["plan"],
      asked,
      marked: false,
    });
  });

  it("見るだけのときも、戻せない物を消す変更で失敗にする", () => {
    expect(apply({ mode: "look", action: "delete" })).toMatchObject({
      status: 1,
      did: ["plan"],
    });
  });

  it("新しいサービスは、承認がなければ当てず、あれば当てる", () => {
    const using = "aws_s3_bucket";
    expect(apply({ using, state: [WAF, PLAN] })).toMatchObject({
      status: 1,
      did: ["plan"],
    });
    rmSync(join(folder, "log"));
    expect(apply({ using, approved: "true" })).toMatchObject({
      status: 0,
      did: ["plan", "apply"],
    });
  });

  it("無料プランに入れなければ、料金のかかる守りを消して失敗にする", () => {
    expect(apply({ state: [WAF], fail: 1 })).toMatchObject({
      status: 1,
      did: ["plan", "apply", `plan -destroy -target=${WAF}`, "apply"],
      stdout: expect.stringContaining("Error: x\napi error A: arn:*** ***\n"),
    });
  });

  it.each([
    ["無料プランに入っている", [WAF, PLAN]],
    ["守りがない", ["aws_s3_bucket.main"]],
    ["今ある物を読めない", undefined],
  ])("失敗しても、%sときは何も消さない", (_, state) => {
    const result = apply({ fail: 1, ...(state && { state }) });
    expect(result).toMatchObject({
      status: 1,
      did: ["plan", "apply"],
      marked: false,
    });
  });

  it("全部消すときは、今ある物の守りだけを外してから消す", () => {
    expect(
      apply({
        mode: "delete",
        action: "delete",
        state: ["aws_dsql_cluster.main"],
      }),
    ).toMatchObject({
      status: 0,
      did: [
        "plan -target=aws_dsql_cluster.main",
        "apply",
        "plan -destroy",
        "apply",
      ],
    });
  });
});

describe("公開の記録に出すもの", () => {
  const clean = (input: string) =>
    spawnSync("bash", ["-c", ". infra/ci/common.sh; clean"], {
      encoding: "utf8",
      input,
    }).stdout;

  it.each([
    ["物の番号", "a.b: Creation complete [id=abc/1]", "a.b: Creation complete"],
    [
      "役割の住所",
      `User: arn:aws:iam::${NUMBER}:role/x is not authorized`,
      "User: arn:*** is not authorized",
    ],
    ["アカウント番号", `id ${NUMBER} です`, "id *** です"],
    ["配信の住所", "https://d1ab2.cloudfront.net/", "https://***/"],
    ["配信の番号", "distribution E1AB2CD3EF4GH5", "distribution ***"],
    ["データベースの番号", `cluster ${"a1".repeat(13)}`, "cluster ***"],
  ])("%sを消す", (_, line, expected) => {
    expect(clean(line)).toBe(expected);
  });

  it("断られた操作の名前は残す", () => {
    const line = "not authorized to perform: wafv2:CreateWebACL";
    expect(clean(line)).toBe(line);
  });
});

describe("断られた理由の取り出し", () => {
  const errors = (...lines: string[]) =>
    spawnSync("bash", ["-c", ". infra/ci/common.sh; reasons"], {
      encoding: "utf8",
      input: lines.join("\n"),
    }).stdout.split("\n");
  // Terraform が、題のあとに付けるもの
  const where = [
    "",
    "  with a.b,",
    "  on a.tf line 1, in resource:",
    "   1: x",
  ];

  it("あとの文に入って折り返された返事を、1行で出す", () => {
    expect(
      errors(
        "a.b: Creating...",
        "Error: creating X",
        ...where,
        "",
        "operation error Y: https response error StatusCode: 403, RequestID: r, api",
        `error AccessDenied: User: arn:aws:iam::${NUMBER}:role/x is not`,
        "authorized to perform: example:Create",
        "",
        "Warning: z",
        "",
        "api error W: no",
      ),
    ).toEqual([
      "Error: creating X",
      "  with a.b,",
      "https response error StatusCode: 403, RequestID: r, api error AccessDenied: User: arn:*** is not authorized to perform: example:Create",
      "",
    ]);
  });

  it("題に入った返事を、2回出さない", () => {
    expect(
      errors("Error: creating X: api error ValidationError: bad", ...where),
    ).toEqual([
      "Error: creating X: ",
      "  with a.b,",
      "api error ValidationError: bad",
      "",
    ]);
  });

  it("2つ断られたら、両方を出す。AWS の返事がなければ、そう出す", () => {
    expect(errors("Error: x", "", "api error A: one", "Error: y", "")).toEqual([
      "Error: x",
      "api error A: one",
      "Error: y",
      "AWS の返事を取り出せなかった",
      "",
    ]);
  });

  it("長い返事は上限で切り、切るところの番号の一部を残さない", () => {
    const limit = Number(
      readFileSync("infra/ci/errors.awk", "utf8").match(/limit = (\d+)/)?.[1],
    );
    // 番号が、ちょうど上限をまたぐ
    const start = "api error A: ";
    const filler = "x".repeat(limit - start.length - 6);
    const line = errors(
      "Error: x",
      "",
      `${start}${filler} ${NUMBER} ${"y".repeat(limit)}`,
    )[1];
    expect(line).toHaveLength(limit);
    expect(line).not.toContain("1");
  });
});

describe("deploy.sh", () => {
  /** applied は、本番に当たっている構成の印 */
  function deploy(applied: string) {
    command(
      "aws",
      `echo "$*" >>"${folder}/log"
case "$*" in
  *config-mark*) ${applied} ;;
  *invoke*) echo '{}' >"\${@: -1}"; echo None ;;
  *) echo bucket ;;
esac`,
    );
    const { status, stdout } = run("deploy.sh", ["prod", folder], {
      GITHUB_RUN_ID: "1",
      GITHUB_RUN_ATTEMPT: "1",
    });
    return {
      status,
      stdout,
      replaced: readFileSync(join(folder, "log"), "utf8").includes(
        "update-function-code",
      ),
    };
  }
  const mark = ". infra/ci/common.sh; config_mark";

  it("今の構成が当たっていれば、入れ替える", () => {
    expect(deploy(mark)).toMatchObject({ status: 0, replaced: true });
  });

  it.each([
    ["前の構成のまま", "echo old"],
    ["まだ作っていない", "echo ResourceNotFoundException >&2; exit 254"],
    ["一度も当て終えていない", "echo 'error (404)' >&2; exit 1"],
  ])("%sなら、入れ替えずに待つ", (_, applied) => {
    expect(deploy(applied)).toMatchObject({ status: 0, replaced: false });
  });

  it("読めない理由が分からなければ、失敗にする", () => {
    expect(deploy("echo AccessDeniedException >&2; exit 254")).toMatchObject({
      status: 1,
      replaced: false,
    });
  });
});

// 仕様: PRC-budget
// 設計: ARC-guards
describe("check-stops.sh", () => {
  /** build は、組み立てを呼んだときのまね。once は、同じ言葉で最初に着いた1回だけ成り立つ */
  function check(
    build: string,
    { used = 1, batch = "echo 1", build: limit = "echo 1" } = {},
  ) {
    command(
      "aws",
      `once() { mkdir "${folder}/$1" 2>/dev/null; }
answer="\${@: -1}"
case "$*" in
  *"get-function --function-name yakiu-stg-batch "*) ${batch} ;;
  *"get-function --function-name yakiu-stg-build "*) ${limit} ;;
  *'"share":0'*) echo '{"errorType":"OverBudgetError"}' >"$answer"; echo Unhandled ;;
  *usage*) echo '{"stg":{"DPU":${used},"MB":0.1}}' >"$answer"; echo None ;;
  *) ${build} ;;
esac`,
    );
    return run("check-stops.sh", ["stg"]);
  }
  const works = `echo '{}' >"$answer"; echo None`;
  const refuses = "echo '(TooManyRequestsException)' >&2; exit 254";

  it("動いている間だけ断る作りなら、重ねて呼ぶので通る", () => {
    const busy = `if once busy; then sleep 1; rmdir "${folder}/busy"; ${works}; else ${refuses}; fi`;
    expect(check(busy).status).toBe(0);
  });

  const denied =
    "echo 'An error occurred (AccessDeniedException): arn:aws:x' >&2; exit 254";

  it.each([
    ["batch", "echo 2", "設定が付いていない"],
    ["build", "echo 2", "設定が付いていない"],
    ["batch", "echo None", "設定が付いていない"],
    ["build", "echo None", "設定が付いていない"],
    ["build", denied, "読めなかった (AccessDeniedException)"],
  ])("%sの上限が「%s」なら、呼ばずに失敗にする", (name, limit, reason) => {
    const { status, stdout, stderr } = check(
      `touch "${folder}/called"; ${works}`,
      { [name]: limit },
    );
    expect(status).toBe(1);
    expect(stdout).toContain(`${name} `);
    expect(stdout).toContain(reason);
    expect(stdout + stderr).not.toContain("arn:");
    expect(existsSync(join(folder, "called"))).toBe(false);
  });

  it("1つだけ動いて、ほかが断られれば通る", () => {
    expect(check(`if once a; then ${works}; else ${refuses}; fi`).status).toBe(
      0,
    );
  });

  it.each([
    ["全部動いた", works, "断られなかった"],
    ["1つも動かない", refuses, "ほかの理由"],
    [
      "ほかの理由で失敗した",
      `if once a; then ${works}; else echo '(AccessDeniedException)' >&2; exit 254; fi`,
      "ほかの理由",
    ],
    [
      "断られたものに、ほかの失敗が混ざった",
      `if once a; then ${works}; elif once b; then echo '(AccessDeniedException)' >&2; exit 254; else ${refuses}; fi`,
      "ほかの理由",
    ],
  ])("%sなら、失敗にする", (_, build, reason) => {
    const { status, stdout } = check(build);
    expect(status).toBe(1);
    expect(stdout).toContain(reason);
  });

  it("使った量が読めなければ、失敗にする", () => {
    expect(check(works, { used: 0 }).status).toBe(1);
  });
});

test("7日で消すのは、渡し終えたプログラムだけで、構成の印は残す", () => {
  const prefix = readFileSync("infra/storage.tf", "utf8").match(
    /prefix = "(.+)"/,
  )?.[1];
  const { stdout } = spawnSync(
    "bash",
    ["-c", ". infra/ci/common.sh; program_key 1 batch; mark_address bucket"],
    { encoding: "utf8" },
  );
  const [program, mark] = stdout.trim().split("\n");
  expect(prefix).toBeDefined();
  expect(program?.startsWith(`${prefix}`)).toBe(true);
  expect(mark?.startsWith(`s3://bucket/${prefix}`)).toBe(false);
});

test("構成の印に入れるファイルと、当てるきっかけのファイルが同じ", () => {
  const paths = readFileSync(".github/workflows/infra.yml", "utf8")
    .split("paths:\n")[1]
    ?.split("  workflow_dispatch")[0]
    ?.match(/(?<=- ).+/g);
  const marked = readFileSync("infra/ci/common.sh", "utf8")
    .match(/sha256sum (infra.+) \|/)?.[1]
    ?.split(" ");
  expect(marked).toBeDefined();
  expect(paths).toEqual(marked);
});

// 変わる物の一覧に出ないので、承認の仕掛けでは見つけられない
test("AWS の設定から、好きなコマンドを動かす書き方を使わない", () => {
  const files = readdirSync("infra").filter((name) => name.endsWith(".tf"));
  expect(files.length).toBeGreaterThan(0);
  const using = files.filter((name) =>
    /provisioner|"external"/.test(readFileSync(join("infra", name), "utf8")),
  );
  expect(using).toEqual([]);
});
