// 仕様: PRC-scoring, SCR-fans
// 勝敗、採点の印、点差のずれ

import type { Score, Side } from "./site";

export type Mark = "◎" | "○" | "×";

/** 勝ったほう。引き分けなら空 */
export function winner(score: Score): Side | null {
  if (score.home === score.visitor) return null;
  return score.home > score.visitor ? "home" : "visitor";
}

export function grade(predicted: Score, result: Score): Mark {
  if (predicted.home === result.home && predicted.visitor === result.visitor)
    return "◎";
  return winner(predicted) === winner(result) ? "○" : "×";
}

/** 予想と結果の点差の開き。点差はホームの得点からビジターの得点を引いて数える */
export function marginError(predicted: Score, result: Score): number {
  return Math.abs(
    predicted.home - predicted.visitor - (result.home - result.visitor),
  );
}

/** 当たった割合（%）。整数に四捨五入する。1つもなければ空 */
export function hitRate(hits: number, total: number): number | null {
  return total === 0 ? null : Math.round((hits / total) * 100);
}
