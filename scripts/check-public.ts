// 仕様: OVW-promises
// 公開リポジトリに入れないものが、コミットに混ざっていないかを見る。push したあとでは、消しても履歴に残るため
// 使い方: node scripts/check-public.ts --staged | --range 元..先
import { execFileSync } from "node:child_process";
import process from "node:process";
import { fileURLToPath } from "node:url";

import { publicProblems } from "../tests/public-files.ts";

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
    git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"),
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
        "--diff-filter=ACMR",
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

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const [mode, range] = process.argv.slice(2);
  const git = gitIn(process.cwd());
  let found: string[];
  if (mode === "--staged") found = stagedProblems(git);
  else if (mode === "--range" && range) found = rangeProblems(git, range);
  else throw new Error("--staged か --range 元..先 を付ける");
  for (const line of found) console.error(line);
  if (found.length > 0) process.exitCode = 1;
}
