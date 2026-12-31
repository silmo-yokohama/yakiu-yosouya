// 仕様: OVW-promises
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { afterEach, beforeEach, expect, test } from "vitest";

import { gitIn, rangeProblems, stagedProblems } from "../scripts/check-public";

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
  commit(["知らせは someone", "mail.test へ"].join("@"));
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
  write("b.md", ["someone", "mail.test"].join("@"));
  git("add", "-A");
  write("b.md", "手元だけ直した");
  expect(stagedProblems(git)).toEqual([
    expect.stringContaining("b.md: メールアドレス"),
  ]);
});
