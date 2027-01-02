// 仕様: SCR-common, SCR-charts, SCR-preseason
// 数字の書き方

import type { Score } from "./site";

/** 符号つき。マイナスは、線の長い記号で書く */
export function signed(value: number, digits: number): string {
  const text = Math.abs(value).toFixed(digits);
  if (Number(text) === 0) return `±${text}`;
  return `${value > 0 ? "+" : "−"}${text}`;
}

/** 貯金。0 には符号を付けない */
export function savingsText(value: number): string {
  return value === 0 ? "0" : signed(value, 0);
}

/** 打率。例: .312、1.000 */
export function averageText(value: number): string {
  return value.toFixed(3).replace(/^0/, "");
}

/** いちばん大きい値を100としたときの長さ（%）。負の数は長さにできないので0にする */
export function share(value: number, max: number): number {
  return max <= 0 ? 0 : (Math.max(0, value) / max) * 100;
}

/** ホームを先に書く。例: 3-2 */
export function scoreText({ home, visitor }: Score): string {
  return `${home}-${visitor}`;
}

const ONE_DIGIT_MAX = 9;

/** どちらかが2桁の点か。同じ字の大きさでは、スマホの幅に収まらない */
export function isWideScore({ home, visitor }: Score): boolean {
  return Math.max(home, visitor) > ONE_DIGIT_MAX;
}
