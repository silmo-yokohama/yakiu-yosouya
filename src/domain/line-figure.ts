// 仕様: SCR-charts
// 数の少ない折れ線の、点の位置

export const LINE_FIGURE = {
  width: 320,
  height: 150,
  baseline: 122,
  /** 左右のあき。端の点の数字が切れない幅 */
  side: 28,
  /** いちばん大きい値の高さ */
  rise: 84,
} as const;

export function linePoints(
  values: readonly number[],
): { x: number; y: number }[] {
  const { width, baseline, side, rise } = LINE_FIGURE;
  const top = Math.max(0, ...values);
  // 負の数があるときだけ、下の端を0より下げる
  const bottom = Math.min(0, ...values);
  const range = top - bottom || 1;
  const step = (width - side * 2) / Math.max(1, values.length - 1);
  return values.map((value, index) => ({
    x: Math.round(side + step * index),
    y: Math.round(baseline - (rise * (value - bottom)) / range),
  }));
}
