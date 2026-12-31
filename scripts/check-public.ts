// 仕様: OVW-promises
// 公開リポジトリに入れないものが、コミットに混ざっていないかを見る。push したあとでは、消しても履歴に残るため
// 使い方: node scripts/check-public.ts --staged | --range 元..先 | --pull-request（題と本文は環境変数 PR_TITLE と PR_BODY）
import { execFileSync } from "node:child_process";
import process from "node:process";
import { fileURLToPath } from "node:url";

import { publicProblems } from "./public-files.ts";

type Git = (...args: string[]) => string;

export const gitIn =
  (cwd: string): Git =>
  (...args) =>
    execFileSync("git", args, {
      cwd,
      encoding: "utf8",
      maxBuffer: 256 * 1024 * 1024,
    });

const names = (output: string) => output.split("\0").filter(Boolean);

/** コミットする前のファイルの問題 */
export function stagedProblems(git: Git): string[] {
  return names(
    git("diff", "--cached", "--name-only", "--diff-filter=ACMRT", "-z"),
  ).flatMap((file) =>
    publicProblems(file, git("show", `:${file}`)).map(
      (why) => `${file}: ${why}`,
    ),
  );
}

/** 範囲の全部のコミットの、足したか変えたファイルと、コミットの文の問題 */
export function rangeProblems(git: Git, range: string): string[] {
  const commits = git("rev-list", "--reverse", range)
    .split("\n")
    .filter(Boolean);
  // 範囲を取り違えて0件のまま合格にしない
  if (commits.length === 0)
    throw new Error(`調べるコミットが0件だった（範囲: ${range}）`);
  return commits.flatMap((commit) => {
    const at = commit.slice(0, 7);
    // マージのコミットは、どの親と比べた違いも見る（-m）
    const files = names(
      git(
        "diff-tree",
        "--root",
        "--no-commit-id",
        "--name-only",
        "--diff-filter=ACMRT",
        "-m",
        "-r",
        "-z",
        commit,
      ),
    );
    return [
      ...[...new Set(files)].flatMap((file) =>
        publicProblems(file, git("show", `${commit}:${file}`)).map(
          (why) => `${at} ${file}: ${why}`,
        ),
      ),
      ...publicProblems(
        "コミットの文",
        git("log", "-1", "--format=%B", commit),
      ).map((why) => `${at} コミットの文: ${why}`),
    ];
  });
}

/** PR の題と本文の問題。題は、マージのときに main のコミットの文になる */
export const pullRequestProblems = (title: string, body: string): string[] => [
  ...publicProblems("PR の題", title).map((why) => `PR の題: ${why}`),
  ...publicProblems("PR の本文", body).map((why) => `PR の本文: ${why}`),
];

function problemsFor(mode: string | undefined, range: string | undefined) {
  const git = gitIn(process.cwd());
  if (mode === "--staged") return stagedProblems(git);
  if (mode === "--range" && range) return rangeProblems(git, range);
  const { PR_TITLE, PR_BODY } = process.env;
  // 本文は空でもよい。題が空なら、受け渡しを間違えている
  if (mode === "--pull-request" && PR_TITLE)
    return pullRequestProblems(PR_TITLE, PR_BODY ?? "");
  throw new Error(
    "--staged、--range 元..先、--pull-request（PR_TITLE が要る）のどれかを付ける",
  );
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const found = problemsFor(process.argv[2], process.argv[3]);
  for (const line of found) console.error(line);
  if (found.length > 0) process.exitCode = 1;
}
