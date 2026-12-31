// 仕様: OVW-promises
import { spawnSync } from "node:child_process";
import { mkdtempSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import { afterEach, beforeEach, describe, expect, test } from "vitest";

import {
  gitIn,
  pullRequestProblems,
  rangeProblems,
  stagedProblems,
} from "./check-public";

// 検査に自分で引っかからないように、つなげて作る
const mail = ["someone", "mail.test"].join("@");

let folder: string;
let git: ReturnType<typeof gitIn>;

const write = (file: string, text: string) => {
  writeFileSync(join(folder, file), text);
};
const commit = (message: string) => {
  git("add", "-A");
  git("commit", "-q", "-m", message);
};

beforeEach(() => {
  folder = mkdtempSync(join(tmpdir(), "check-public-"));
  git = gitIn(folder);
  git("init", "-q");
  git("config", "user.name", "見本");
  git("config", "user.email", "sample@example.com");
  git("config", "commit.gpgsign", "false");
  // この PC の共通のフックを、見本のリポジトリで動かさない
  git("config", "core.hooksPath", "/dev/null");
  write("a.md", "はじめ");
  commit("はじめ");
  git("tag", "start");
});
afterEach(() => {
  rmSync(folder, { recursive: true });
});

test("途中で入れて、あとで消したものも見つける", () => {
  write("games.csv", "1,2");
  commit("足す");
  rmSync(join(folder, "games.csv"));
  commit("消す");
  expect(rangeProblems(git, "start..HEAD")).toEqual([
    expect.stringContaining("games.csv: 絵、集めた記録"),
  ]);
});

test("コミットの文に入れたものも見つける", () => {
  write("a.md", "直し");
  commit(`知らせは ${mail} へ`);
  expect(rangeProblems(git, "start..HEAD")).toEqual([
    expect.stringContaining("コミットの文: メールアドレス"),
  ]);
});

test("入れないものがなければ、何も出さない", () => {
  write("a.md", "直し");
  commit("直し");
  expect(rangeProblems(git, "start..HEAD")).toEqual([]);
});

test("調べるコミットが0件なら、合格にせず止まる", () => {
  expect(() => rangeProblems(git, "HEAD..HEAD")).toThrow("0件");
});

test("コミットする前のファイルは、手元の形ではなく、入れようとしている形を見る", () => {
  write("b.md", mail);
  git("add", "-A");
  write("b.md", "手元だけ直した");
  expect(stagedProblems(git)).toEqual([
    expect.stringContaining("b.md: メールアドレス"),
  ]);
});

test("コミットする前に消したファイルは、見ない", () => {
  git("rm", "-q", "a.md");
  expect(stagedProblems(git)).toEqual([]);
});

test("ファイルの種類を変えたコミットの中身も見る", () => {
  symlinkSync("a.md", join(folder, "x.md"));
  commit("つなぎを足す");
  rmSync(join(folder, "x.md"));
  write("x.md", mail);
  git("add", "-A");
  expect(stagedProblems(git)).toHaveLength(1);
  git("commit", "-q", "-m", "ふつうのファイルに変える");
  rmSync(join(folder, "x.md"));
  commit("消す");
  expect(rangeProblems(git, "start..HEAD")).toEqual([
    expect.stringContaining("x.md: メールアドレス"),
  ]);
});

test("マージでぶつかりを直したときに入れたものも見つける", () => {
  git("checkout", "-q", "-b", "side");
  write("a.md", "横");
  commit("横の直し");
  git("checkout", "-q", "-");
  write("a.md", "本流");
  commit("本流の直し");
  expect(() => git("merge", "-q", "side")).toThrow();
  write("a.md", mail);
  commit("マージ");
  expect(rangeProblems(git, "start..HEAD")).toEqual([
    expect.stringContaining("a.md: メールアドレス"),
  ]);
});

test("PR の題と本文を、どちらも見る", () => {
  expect(pullRequestProblems("feat: 足す", "本文")).toEqual([]);
  expect(pullRequestProblems(mail, "")).toEqual([
    expect.stringContaining("PR の題: メールアドレス"),
  ]);
  expect(pullRequestProblems("feat: 足す", mail)).toEqual([
    expect.stringContaining("PR の本文: メールアドレス"),
  ]);
});

describe("コマンドとして動かしたとき", () => {
  const run = (args: string[], env = {}) =>
    spawnSync(
      process.execPath,
      [fileURLToPath(new URL("check-public.ts", import.meta.url)), ...args],
      {
        cwd: folder,
        encoding: "utf8",
        env: { ...process.env, PR_TITLE: "", PR_BODY: "", ...env },
      },
    );

  test("見つけたら、場所を出して失敗で終わる", () => {
    write("b.md", mail);
    git("add", "-A");
    const { status, stderr } = run(["--staged"]);
    expect(status).toBe(1);
    expect(stderr).toContain("b.md: メールアドレス");
    expect(stderr).not.toContain(mail);
  });

  test("なければ、成功で終わる", () => {
    write("a.md", "直し");
    commit("直し");
    expect(run(["--range", "start..HEAD"]).status).toBe(0);
    expect(run(["--pull-request"], { PR_TITLE: "feat: 足す" }).status).toBe(0);
  });

  test.each([[[]], [["--range"]], [["--pull-request"]]])(
    "見るものを渡さない %j は、合格にせず止まる",
    (args) => {
      const { status, stderr } = run(args);
      expect(status).toBe(1);
      expect(stderr).toContain("どれかを付ける");
    },
  );
});
