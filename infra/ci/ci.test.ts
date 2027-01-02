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
    /** 承認の済んだサービス */
    approved?: string;
  } = {},
) {
  const { mode = "apply", action = "create", state, fail = 0 } = options;
  // 今ある物。ふだんは、作る物と同じサービスをもう使っている
  const { using = "aws_dsql_cluster", approved = "" } = options;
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
    APPROVED_SERVICES: approved,
    GITHUB_OUTPUT: output,
  });
  const asked = readFileSync(output, "utf8");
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
    ["もう使っているサービスなら、承認を求めない", "aws_dsql_cluster", ""],
    [
      "新しいサービスなら、名前を渡して承認を求める",
      "aws_s3_bucket",
      "services=aws_dsql\n",
    ],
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

  it.each([
    ["承認がない", ""],
    ["承認のあとに増えた", "aws_sns aws_sqs"],
  ])("新しいサービスは、%sなら当てない", (_, approved) => {
    const using = "aws_s3_bucket";
    expect(apply({ using, approved, state: [WAF, PLAN] })).toMatchObject({
      status: 1,
      did: ["plan"],
    });
  });

  it("新しいサービスは、承認したものに入っていれば当てる", () => {
    expect(
      apply({ using: "aws_s3_bucket", approved: "aws_dsql aws_sns" }),
    ).toMatchObject({ status: 0, did: ["plan", "apply"] });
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

// 変わる物の一覧に出ないので、承認の仕掛けでは見つけられない。別のフォルダや外から取り込む module は、中を見ていないので使わない
test("AWS の設定から、好きなコマンドを動かす書き方を使わない", () => {
  const files = readdirSync("infra").filter((name) =>
    /\.tf(\.json)?$/.test(name),
  );
  expect(files.length).toBeGreaterThan(0);
  const using = files.filter((name) =>
    /provisioner|\bexternal\b|^\s*module\s|"module"/m.test(
      readFileSync(join("infra", name), "utf8"),
    ),
  );
  expect(using).toEqual([]);
});

describe("infra.yml の承認の仕掛け", () => {
  const workflow = readFileSync(".github/workflows/infra.yml", "utf8");
  /** 1つの job を文字で切り出す */
  const job = (name: string) =>
    workflow.split(`\n  ${name}:\n`)[1]?.split(/\n(?= {2}\S)/)[0] ?? "";
  const look = job("look");
  const approve = job("approve");
  const applying = job("apply");

  it("承認は、役割を借りられない job で、承認者の付いた環境を待つ", () => {
    expect(approve).toContain("environment: aws-danger\n");
    expect(approve).not.toContain("id-token");
    expect(approve).toContain("grep -qx required_reviewers");
    expect(approve).toMatch(/exit 1\n {10}fi\n {10}echo "attempt=/);
  });

  it("消すときと、新しいサービスがあるときに、承認を待つ", () => {
    expect(approve).toContain(
      "(inputs.mode == 'delete' || needs.look.outputs.stg != '' || needs.look.outputs.prod != '')",
    );
  });

  it("今の回の承認だけを数え、見せたサービスだけを渡す", () => {
    expect(applying).toContain(
      "APPROVED: ${{ needs.approve.result == 'success' && needs.approve.outputs.attempt == github.run_attempt }}",
    );
    for (const place of ["stg", "prod"])
      expect(applying).toContain(
        `APPROVED_SERVICES: \${{ env.APPROVED == 'true' && needs.look.outputs.${place} || '' }}\n        run: infra/ci/apply.sh ${place} apply\n`,
      );
  });

  it("消すときは、今の回の承認がなければ、役割を借りる前に止まる", () => {
    const guard = applying.search(
      / {8}if: inputs\.mode == 'delete' && env\.APPROVED != 'true'\n {8}run: \|\n {10}echo .+\n {10}exit 1\n/,
    );
    expect(guard).toBeGreaterThan(-1);
    expect(applying.indexOf("infra/ci/login.sh")).toBeGreaterThan(guard);
    expect(applying.indexOf('apply.sh "${PLACE}" delete')).toBeGreaterThan(
      guard,
    );
  });

  it("見る job と当てる job は、同じ環境で、今の main を取る", () => {
    expect(look).toContain("environment: &role-place aws-apply\n");
    expect(applying).toContain("environment: *role-place\n");
    expect(look).toMatch(
      /- &main\n {8}uses: actions\/checkout@\S+\n {8}with:\n {10}ref: main\n/,
    );
    expect(applying).toContain("- *main\n");
    expect(workflow.match(/actions\/checkout/g)).toHaveLength(1);
  });

  it("消すときは、打った言葉を最初に確かめ、違えば止まる", () => {
    const first = look.split("    steps:\n")[1]?.split(/\n {6}(?=[-#])/)[0];
    expect(first).toMatch(
      /^ {6}- name: 消すときの確かめ\n {8}if: inputs\.mode == 'delete'\n/,
    );
    expect(first).toMatch(
      / {10}if \[ "\$\{CONFIRM\}" != "\$\{PLACE\} を消す" \]; then\n {12}echo .+\n {12}exit 1\n {10}fi$/,
    );
  });
});

// 設計: ARC-services
describe("合言葉のメール", () => {
  /** changed は、合言葉を最後に変えた時刻。AWS のまねは、頼み方が違えば断る。暗号のまま読む、宛先を取り違える、に気づくため */
  function mail(changed: Date, confirmed = "1", refused = false) {
    command(
      "aws",
      `case "$*" in
  *--with-decryption*/yakiu/stg/site-password*) echo '{"Parameter":{"Value":"架空の合言葉","LastModifiedDate":"${changed.toISOString()}"}}' ;;
  */yakiu/stg/site-url*) echo '{"Parameter":{"Value":"https://sample.example/"}}' ;;
  *get-function-configuration*yakiu-stg-batch*Variables.ALERT_TOPIC*) echo topic ;;
  *get-topic-attributes*'--topic-arn topic '*) echo ${confirmed} ;;
  *publish*'--topic-arn topic '*)
    if ${refused}; then
      echo '(AccessDeniedException) 架空の合言葉 https://sample.example/' >&2
      exit 1
    fi
    for word in "$@"; do case "$word" in file://*) cp "\${word#file://}" "${folder}/sent" ;; esac; done ;;
  *) exit 1 ;;
esac`,
    );
    const result = run("mail-site.sh", []);
    const sent = join(folder, "sent");
    return {
      ...result,
      sent: existsSync(sent) ? readFileSync(sent, "utf8") : undefined,
    };
  }
  /** 隠す印の行は、GitHub が記録に出さない */
  const shown = (text: string) =>
    text
      .split("\n")
      .filter((line) => !line.startsWith("::add-mask::"))
      .join("\n");

  it("変わってすぐの回は、押すだけで開く住所を送り、記録には出さない", () => {
    const { status, stdout, stderr, sent } = mail(new Date());
    expect(status).toBe(0);
    expect(sent).toContain("https://fan:架空の合言葉@sample.example/");
    expect(shown(stdout) + stderr).not.toMatch(/架空の合言葉|sample\.example/);
  });

  it("1時間より前に変わったきりなら送らない", () => {
    const { status, sent } = mail(new Date(Date.now() - 2 * 3600 * 1000));
    expect(status).toBe(0);
    expect(sent).toBeUndefined();
  });

  it("宛先が確かめられていなければ、送らずに失敗にする", () => {
    const { status, sent } = mail(new Date(), "0");
    expect(status).toBe(1);
    expect(sent).toBeUndefined();
  });

  it("AWS に断られたら、種類だけを出して失敗にする", () => {
    const { status, stdout, stderr } = mail(new Date(), "1", true);
    expect(status).toBe(1);
    expect(stderr).toContain("(AccessDeniedException)");
    expect(shown(stdout) + stderr).not.toMatch(/架空の合言葉|sample\.example/);
  });
});

// 設計: ARC-guards
describe("サイトの入口の確かめ", () => {
  /** answers は、正しい合言葉で聞くたびに返る番号。尽きたら最後のものを返し続ける */
  function check(answers: string[]) {
    command(
      "aws",
      `case "$*" in
  *site-password*) echo right ;;
  *site-url*) echo https://sample.example/ ;;
  *SITE_BUCKET*) echo bucket ;;
  *) echo 0 ;;
esac`,
    );
    command("sleep", `echo >> "${folder}/waits"`);
    command(
      "curl",
      `case "$*" in
  *amazonaws.com*) printf 403 ;;
  *"-K -"*)
    if grep -q right; then
      answers=(${answers.join(" ")})
      echo >> "${folder}/asked"
      n=$(wc -l < "${folder}/asked")
      printf '%s' "\${answers[n - 1]:-\${answers[-1]}}"
    else
      printf 401
    fi ;;
  *) printf 401 ;;
esac`,
    );
    const { status } = run("check-site.sh", ["stg"], { AWS_REGION: "here" });
    const waits = join(folder, "waits");
    return {
      status,
      waits: existsSync(waits) ? readFileSync(waits, "utf8").length : 0,
    };
  }

  it.each([
    ["行き渡るまで待つ", ["401", "401", "200"], 0, 2],
    ["行き渡らなければ失敗にする", ["401"], 1, 18],
    ["まだ何も置いていなくても通す", ["404"], 0, 0],
    ["ほかの失敗は待たない", ["000"], 1, 0],
  ])("%s", (_, answers, status, waits) => {
    expect(check(answers)).toEqual({ status, waits });
  });
});
