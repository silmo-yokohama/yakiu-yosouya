// 仕様: SCR-common
// 設計: ARC-pages, ARC-guards
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";

import { expect, test } from "vitest";

interface Request {
  uri: string;
  headers: Record<string, { value: string }>;
}
interface Answer extends Partial<Request> {
  statusCode?: number;
  headers: Record<string, { value: string }>;
}
type Handler = (event: { request: Request }) => Answer;

const source = readFileSync(
  new URL("viewer-request.js", import.meta.url),
  "utf8",
);

/** Terraform と同じように値を入れ替えてから読む */
async function load(password: string): Promise<Handler> {
  const hash = password && createHash("sha256").update(password).digest("hex");
  const code = `${source.replace("__PASSWORD_SHA256__", hash)}\nexport { handler };`;
  const url = `data:text/javascript;base64,${Buffer.from(code).toString("base64")}`;
  const loaded = (await import(/* @vite-ignore */ url)) as { handler: Handler };
  return loaded.handler;
}

const ask = (uri: string, password?: string) => ({
  request: {
    uri,
    headers:
      password === undefined
        ? {}
        : {
            authorization: {
              value: `Basic ${Buffer.from(`だれでも:${password}`).toString("base64")}`,
            },
          },
  },
});

test("合言葉が合えば見られる", async () => {
  const handler = await load("a:b");
  expect(handler(ask("/about/", "a:b")).uri).toBe("/about/index.html");
});

test.each([undefined, "", "ちがう"])(
  "合言葉が %s なら、中身を出さずに聞き返す",
  async (password) => {
    const answer = (await load("正しい"))(ask("/", password));
    expect(answer.statusCode).toBe(401);
    expect(answer.headers["www-authenticate"]?.value).toMatch(/^Basic /);
  },
);

test("合言葉のない形にすると、誰でも見られる", async () => {
  expect((await load(""))(ask("/")).uri).toBe("/index.html");
});

test("ファイルの住所は変えない", async () => {
  const handler = await load("");
  expect(handler(ask("/_astro/a.B1.css")).uri).toBe("/_astro/a.B1.css");
  expect(handler(ask("/games/x/reasons.json")).uri).toBe(
    "/games/x/reasons.json",
  );
});

test("/ を付け忘れた住所は、付けた住所へ移す", async () => {
  const answer = (await load(""))(ask("/results/2031"));
  expect(answer.statusCode).toBe(301);
  expect(answer.headers["location"]?.value).toBe("/results/2031/");
});

test("よそのサイトへ飛ばす住所は作らない", async () => {
  expect((await load(""))(ask("//example.com/a")).statusCode).toBe(404);
});
