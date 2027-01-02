// 仕様: PRC-stop
// 設計: ARC-layers, ARC-guards
// 組み立てに使うデータを読む入口。ページは、ここが返す形だけを知っている。
// 本物は Python が書き出した JSON（batch/yakiu/jobs/site.py）。SITE_DATA に置き場所がないときは、架空の見本を読む

import { readFileSync } from "node:fs";

import type { Site, Switches, WrittenSite } from "../domain/site";
import { stoppedSources, withoutStopped } from "../domain/stop";
import { SCENES, sampleSite } from "./sample";
import type { Scene } from "./sample";

/** 見たい場面の名前。例: SITE_SCENE=night npm run dev */
export function sceneOf(name: string | undefined): Scene {
  if (name === undefined || name === "") return "morning";
  const found = SCENES.find((scene) => scene === name);
  if (!found)
    throw new Error(`SITE_SCENE は ${SCENES.join("、")} のどれかにする`);
  return found;
}

interface Loaded {
  readonly site: WrittenSite;
  readonly switches: Switches;
}

let loaded: { from: string; data: Loaded } | undefined;

function load(file: string): Loaded {
  return file === ""
    ? sampleSite(sceneOf(process.env["SITE_SCENE"]))
    : (JSON.parse(readFileSync(file, "utf8")) as Loaded);
}

export function loadSite(): Site {
  // 1シーズンぶんの予想が入るので、ページごとに読み直さない。場所が変わったら読み直す
  const from = process.env["SITE_DATA"] ?? "";
  if (loaded?.from !== from) loaded = { from, data: load(from) };
  const { site, switches } = loaded.data;
  return withoutStopped(site, stoppedSources(switches));
}
