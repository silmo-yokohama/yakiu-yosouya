// 仕様: SCR-common
// 設計: ARC-pages
// 組み立てたページのうち、何を S3 に置き、何を消すかを決める。
// Lambda が TypeScript をそのまま読むかは保証がないので、JavaScript で書き、型は JSDoc で付ける

/**
 * @typedef {{ key: string, hash: string }} Built 組み立てでできたファイル。hash は中身の MD5（S3 の ETag と比べる）
 * @typedef {{ key: string, etag: string }} Stored S3 に今あるもの
 * @typedef {Record<string, string>} Retired 使わなくなった部品と、その時刻
 */

/** 使わなくなった部品の覚え書き。S3 に一緒に置く */
export const RETIRED = "retired.json";
/** 絵は手で置くので、組み立てになくても消さない */
const PICTURES = "pictures/";
/** 中身で名前が変わる部品。中身は変わらない */
const ASSETS = "_astro/";
/** 古いページを開いている人のために、使わなくなった部品を残す長さ */
const KEEP_ASSETS_MS = 24 * 60 * 60 * 1000;

/** @type {Record<string, string>} */
const TYPES = {
  css: "text/css; charset=utf-8",
  html: "text/html; charset=utf-8",
  js: "text/javascript; charset=utf-8",
  json: "application/json; charset=utf-8",
  svg: "image/svg+xml",
  txt: "text/plain; charset=utf-8",
  xml: "application/xml; charset=utf-8",
};

/**
 * @param {readonly Built[]} built
 * @param {readonly Stored[]} stored
 * @param {Retired} before 前の回の覚え書き
 * @param {Date} now
 * @returns {{ parts: string[], pages: string[], remove: string[], retired: Retired }}
 */
export function planUpload(built, stored, before, now) {
  const etags = new Map(stored.map((x) => [x.key, x.etag.replaceAll('"', "")]));
  const keys = new Set(built.map((x) => x.key));
  // 中身の同じものは置き直さない。置く回数で料金がかかるため。
  // headersOf だけを変えても、前からあるファイルには効かない
  const changed = built
    .filter((x) => etags.get(x.key) !== x.hash)
    .map((x) => x.key);
  /** @type {Retired} */
  const retired = {};
  const remove = [];
  for (const { key } of stored) {
    if (keys.has(key) || key === RETIRED || key.startsWith(PICTURES)) continue;
    const since = before[key] ?? now.toISOString();
    if (
      key.startsWith(ASSETS) &&
      now.getTime() - Date.parse(since) < KEEP_ASSETS_MS
    )
      retired[key] = since;
    else remove.push(key);
  }
  return {
    // 部品を先に置く。ページを先に置くと、まだない部品を読みに行くため
    parts: changed.filter((key) => !key.endsWith(".html")),
    pages: changed.filter((key) => key.endsWith(".html")),
    remove,
    retired,
  };
}

/**
 * @param {string} key
 * @returns {{ ContentType: string, CacheControl: string }}
 */
export function headersOf(key) {
  const type = TYPES[key.slice(key.lastIndexOf(".") + 1)];
  // 知らない種類のまま置くと、開いたときに落とすファイルとして扱われる
  if (!type) throw new Error(`${key} の種類が分からない`);
  return {
    ContentType: type,
    CacheControl: key.startsWith(ASSETS)
      ? "public, max-age=31536000, immutable"
      : "public, max-age=60",
  };
}
