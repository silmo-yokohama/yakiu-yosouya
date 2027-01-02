// 仕様: PRC-trouble
// 設計: ARC-services, ARC-pages
// ページに出すデータを取る。S3 とのやりとりは read で受け取り、AWS につながずに試せるようにする
import { createHash } from "node:crypto";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";

// Python の側（batch/yakiu/store/copies.py）も、この2つの名前で置く
const SITE_FILE = "site.json";
const SWITCHES_FILE = "switches.json";

async function readIfAny(read, name) {
  try {
    return (await read(name)) ?? "";
  } catch (error) {
    // 権限がないときなどを見本で隠さないように、ほかの失敗は上げる
    if (error.name !== "NoSuchKey") throw error;
    return "";
  }
}

/** 取ったデータを folder に置き、その場所を返す。まだなければ空を返し、架空の見本で組み立てる */
export async function takeData(read, folder) {
  let text = await readIfAny(read, SITE_FILE);
  if (text === "") return "";
  // 書き出したあとにスイッチを切っても当たるように、今の値で置き換える（PRC-stop）
  const switches = await readIfAny(read, SWITCHES_FILE);
  if (switches !== "")
    text = JSON.stringify({
      ...JSON.parse(text),
      switches: JSON.parse(switches),
    });
  // Lambda は前の回の続きで動くことがある。読む側が古い中身を使い回さないように、名前に中身の印を付ける
  const mark = createHash("sha256").update(text).digest("hex").slice(0, 16);
  rmSync(folder, { recursive: true, force: true });
  mkdirSync(folder, { recursive: true });
  const file = join(folder, `site-${mark}.json`);
  writeFileSync(file, text);
  return file;
}
