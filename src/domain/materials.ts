// 仕様: SCR-game, PRC-estimate
// 材料ごとの有利不利の表に、何をどの長さで並べるか

import { share } from "./format";
import { longest } from "./shapes";
import type { Material, Side } from "./site";

/** これより小さい差は、互角として出す（点） */
const EVEN_RUNS = 0.03;
/** 差があると分かる、いちばん短い棒の長さ（%） */
const SHORTEST_BAR = 3;

export interface MaterialRow {
  readonly material: Material;
  /** 有利なほう。互角なら空 */
  readonly side: Side | null;
  readonly runs: number;
  /** 棒の長さ（%） */
  readonly length: number;
}

export interface MaterialBoard {
  /** 差の大きい順 */
  readonly decided: readonly MaterialRow[];
  readonly even: readonly MaterialRow[];
  readonly reference: readonly MaterialRow[];
}

/** 小数の足し引きで出る細かいずれを落とす */
const gapOf = (material: Material) =>
  Math.round((material.runs.home - material.runs.visitor) * 100) / 100;

export function materialBoard(materials: readonly Material[]): MaterialBoard {
  const max = longest(materials.map((m) => Math.abs(gapOf(m))));
  const rows = materials.map((material): MaterialRow => {
    const gap = gapOf(material);
    const even = Math.abs(gap) < EVEN_RUNS;
    return {
      material,
      side: even ? null : gap > 0 ? "home" : "visitor",
      runs: Math.abs(gap),
      length: even ? 0 : Math.max(SHORTEST_BAR, share(Math.abs(gap), max)),
    };
  });
  const scored = rows.filter((row) => row.material.inScore);
  return {
    decided: scored
      .filter((row) => row.side !== null)
      .sort((a, b) => b.runs - a.runs),
    even: scored.filter((row) => row.side === null),
    reference: rows.filter((row) => !row.material.inScore),
  };
}
