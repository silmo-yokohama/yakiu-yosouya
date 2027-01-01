// 設計: ARC-guards
// AWS と Terraform をまねたコマンドに替えて、当てる手順の判断と、公開の記録に出るものを確かめる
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
import { afterEach, beforeEach, describe, expect, it, test } from "vitest";

const WAF = "aws_wafv2_web_acl.site";
const PLAN = "aws_pricingplanmanager_subscription.site";
let folder: string;

function command(name: string, script: string) {
  const file = join(folder, name);
  writeFileSync(file, `#!/usr/bin/env bash\n${script}`);
  chmodSync(file, 0o755);
}
beforeEach(() => {
  folder = mkdtempSync(join(tmpdir(), "ci-"));
});
afterEach(() => {
  rmSync(folder, { recursive: true });
});

/** state は今ある物。fail は、何回目の当てる操作が失敗するか。reason は、そのときの返事 */
function apply(
  options: {
    mode?: string;
    action?: string;
    state?: string[];
    fail?: number;
    reason?: string[];
  } = {},
) {
  const {
    mode = "apply",
    action = "create",
    state,
    fail = 0,
    reason = [],
  } = options;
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
  "show -json") echo '{"resource_changes":[{"address":"a.b","type":"aws_dsql_cluster","change":{"actions":["${action}"],"after":{}}}]}' ;;
  "state list") ${state ? `printf '%s\\n' ${state.map((x) => `'${x}'`).join(" ")}` : "exit 1"} ;;
  apply*) if [ "$(grep -c ^apply "${folder}/log")" = ${fail} ]; then printf '%s\\n' ${["Error: x", "  with a.b", ...reason].map((x) => `'${x}'`).join(" ")}; exit 1; fi; echo "a.b: Creation complete" ;;
esac`,
  );
  const { status, stdout } = spawnSync(
    "bash",
    ["infra/ci/apply.sh", "stg", mode],
    {
      encoding: "utf8",
      env: {
        ...process.env,
        TF_STATE_BUCKET: "example",
        AWS_REGION: "example",
        PATH: `${folder}:${process.env.PATH}`,
      },
    },
  );
  const did = readFileSync(join(folder, "log"), "utf8")
    .split("\n")
    .filter((line) => /^(plan|apply)/.test(line))
    .map((line) =>
      line
        .replace(/-no-color|-out=\S+|\S+\.tfplan/g, "")
        .trim()
        .replace(/\s+/g, " "),
    );
  return { status, stdout, did, marked: existsSync(join(folder, "marks")) };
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

  it("無料プランに入れなければ、料金のかかる守りを消して失敗にする", () => {
    expect(apply({ state: [WAF], fail: 1 })).toMatchObject({
      status: 1,
      did: ["plan", "apply", `plan -destroy -target=${WAF}`, "apply"],
    });
  });

  const number = "1234".repeat(3);
  it.each([
    [
      "折り返された返事",
      [
        "api error AccessDeniedException: User:",
        `arn:aws:iam::${number}:role/x is not authorized to perform:`,
        "example:Create",
      ],
      "api error AccessDeniedException: User: arn:*** is not authorized to perform: example:Create",
    ],
    [
      "名前が Error で終わる返事",
      ["api error ValidationError: bad"],
      "api error ValidationError: bad",
    ],
    [
      "api error と書かない返事",
      ["https response error StatusCode: 403, AccessDenied: no"],
      "https response error StatusCode: 403, AccessDenied: no",
    ],
    ["AWS の返事でない失敗", ["timeout"], "AWS の返事を取り出せなかった"],
  ])("断られた理由を出す: %s", (_, reason, expected) => {
    expect(apply({ state: [], fail: 1, reason }).stdout).toContain(expected);
  });

  it("2つ断られたら、両方の理由を出す", () => {
    const reason = ["api error A: one", "Error: y", "api error B: two"];
    const { stdout } = apply({ state: [], fail: 1, reason });
    expect(stdout).toMatch(/^api error A: one *\napi error B: two/m);
  });

  it("長い理由を切るところに番号があっても、番号の一部を残さない", () => {
    const reason = [`api error A: ${"x".repeat(381)} ${number}`];
    const { stdout } = apply({ state: [], fail: 1, reason });
    expect(stdout).toContain("api error A: xxx");
    expect(stdout).not.toContain("1234");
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
    spawnSync("sed", ["-E", "-f", "infra/ci/clean.sed"], {
      encoding: "utf8",
      input,
    }).stdout;
  // 架空の番号。そのまま書くと、入れないものの検査に当たるので、組み立てる
  const number = "1234".repeat(3);

  it.each([
    ["物の番号", "a.b: Creation complete [id=abc/1]", "a.b: Creation complete"],
    [
      "役割の住所",
      `User: arn:aws:iam::${number}:role/x is not authorized`,
      "User: arn:*** is not authorized",
    ],
    ["アカウント番号", `id ${number} です`, "id *** です"],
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
    const { status, stdout } = spawnSync(
      "bash",
      ["infra/ci/deploy.sh", "prod", folder],
      {
        encoding: "utf8",
        env: {
          ...process.env,
          GITHUB_RUN_ID: "1",
          GITHUB_RUN_ATTEMPT: "1",
          PATH: `${folder}:${process.env.PATH}`,
        },
      },
    );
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
