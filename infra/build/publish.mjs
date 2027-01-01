// 仕様: SCR-common
// 設計: ARC-services, ARC-pages
// 組み立てたページを S3 に置く。S3 とのやりとりは bucket で受け取り、AWS につながずに試せるようにする
import { createHash } from "node:crypto";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { headersOf, planUpload, RETIRED } from "./upload.mjs";

/**
 * @typedef {object} Bucket
 * @property {(token?: string) => Promise<{ files: import("./upload.mjs").Stored[], next?: string | undefined }>} list
 * @property {(key: string) => Promise<string>} read
 * @property {(key: string, body: string | Buffer, headers: ReturnType<typeof headersOf>) => Promise<unknown>} put
 * @property {(keys: string[]) => Promise<number>} remove 消せなかった数を返す
 */

// 1回に消せる数の上限（S3 の決まり）
const REMOVE_AT_ONCE = 1000;
const PUT_AT_ONCE = 20;

/** @param {string} out */
function readBuilt(out) {
  return readdirSync(out, { recursive: true, encoding: "utf8" })
    .map((name) => join(out, name))
    .filter((path) => statSync(path).isFile())
    .map((path) => ({
      key: relative(out, path),
      hash: createHash("md5").update(readFileSync(path)).digest("hex"),
    }));
}

/** @param {Bucket} bucket */
async function readStored(bucket) {
  const stored = [];
  /** @type {string | undefined} */
  let token;
  do {
    const page = await bucket.list(token);
    stored.push(...page.files);
    token = page.next;
  } while (token);
  return stored;
}

/**
 * @template T
 * @param {readonly T[]} items
 * @param {number} size
 */
function chunks(items, size) {
  return Array.from({ length: Math.ceil(items.length / size) }, (_, i) =>
    items.slice(i * size, (i + 1) * size),
  );
}

/**
 * 返すものは公開の記録（GitHub の Actions）に出るので、数だけにする
 * @param {Bucket} bucket
 * @param {string} out 組み立てたページのあるフォルダ
 * @param {Date} now
 */
export async function publish(bucket, out, now) {
  const built = readBuilt(out);
  const stored = await readStored(bucket);
  const before = stored.some((x) => x.key === RETIRED)
    ? JSON.parse(await bucket.read(RETIRED))
    : {};
  const plan = planUpload(built, stored, before, now);
  // ページより先に、ページが読む部品を全部置き終える
  for (const keys of [
    ...chunks(plan.parts, PUT_AT_ONCE),
    ...chunks(plan.pages, PUT_AT_ONCE),
  ])
    await Promise.all(
      keys.map((key) =>
        bucket.put(key, readFileSync(join(out, key)), headersOf(key)),
      ),
    );
  for (const keys of chunks(plan.remove, REMOVE_AT_ONCE)) {
    const failed = await bucket.remove(keys);
    if (failed > 0) throw new Error(`${failed} 件を消せなかった`);
  }
  if (JSON.stringify(plan.retired) !== JSON.stringify(before))
    await bucket.put(RETIRED, JSON.stringify(plan.retired), headersOf(RETIRED));
  return {
    ファイル: built.length,
    置いた: plan.parts.length + plan.pages.length,
    消した: plan.remove.length,
  };
}
