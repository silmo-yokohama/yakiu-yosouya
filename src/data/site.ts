// 仕様: PRC-stop
// 設計: ARC-layers, ARC-guards
// 組み立てに使うデータを読む入口。ページは、ここが返す形だけを知っている。
// 本物の渡し方は T3 の前に決める（docs/roadmap.md の「未決のこと」）。それまでは架空の見本を読む

import type { Site } from "../domain/site";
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

export function loadSite(): Site {
  const { site, switches } = sampleSite(sceneOf(process.env["SITE_SCENE"]));
  return withoutStopped(site, stoppedSources(switches));
}
