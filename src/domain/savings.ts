// 仕様: SCR-top
// 貯金の折れ線の形。線の位置と、なぞった日の貯金を出す

import { addDays, daysBetween } from "./dates";
import { savingsText } from "./format";
import type { IsoDate, LeagueStandings, SavingsPoint } from "./site";
import { TEAMS } from "./teams";
import type { TeamCode } from "./teams";

/** 図の大きさ。横320pxのスマホでも字が読めるように、字の幅から決めた */
export const CHART = {
  width: 354,
  height: 286,
  left: 28,
  right: 250,
  top: 12,
  bottom: 262,
} as const;

/** 横線を引く間隔（貯金の数） */
const STEP = 10;
/** 球団名の札を、重ならないように離す幅 */
const LABEL_GAP = 21;

export interface ChartLine {
  readonly team: TeamCode;
  readonly path: string;
  readonly last: number;
  readonly endY: number;
  readonly labelY: number;
  readonly labelWidth: number;
}

export interface SavingsChart {
  readonly from: IsoDate;
  readonly days: number;
  readonly ticks: readonly {
    readonly y: number;
    readonly text: string;
    readonly zero: boolean;
  }[];
  readonly months: readonly { readonly x: number; readonly text: string }[];
  readonly lines: readonly ChartLine[];
}

type Series = LeagueStandings["savings"];

/** その日までの、いちばん新しい貯金。まだ試合がなければ 0 */
export function savingsAt(
  points: readonly SavingsPoint[],
  date: IsoDate,
): number {
  return points.filter((point) => point.date <= date).at(-1)?.value ?? 0;
}

export function xOfDay(day: number, days: number): number {
  return CHART.left + (day / Math.max(days, 1)) * (CHART.right - CHART.left);
}

/** 図の横の位置から、開幕からの日数を出す。図の外は端に寄せる */
/** 右の端の日をなぞりやすくする、はみ出しの幅 */
const TOUCH_MARGIN = 6;

export function dayOfX(x: number, days: number): number {
  const ratio = (x - CHART.left) / (CHART.right - CHART.left);
  return Math.min(days, Math.max(0, Math.round(ratio * days)));
}

/** その日の貯金を、多い順に並べる */
export function readingAt(
  series: Series,
  date: IsoDate,
): { team: TeamCode; value: number }[] {
  return series
    .map(({ team, points }) => ({ team, value: savingsAt(points, date) }))
    .sort((a, b) => b.value - a.value);
}

/** 上下に並ぶ札を、間が空くまで少しずつ離す */
function spread(positions: readonly number[]): number[] {
  const placed: number[] = [];
  for (const y of positions)
    placed.push(Math.max(y, (placed.at(-1) ?? -Infinity) + LABEL_GAP));
  // 下にはみ出したぶんは、下から順に押し戻す
  let limit = CHART.bottom;
  for (let i = placed.length - 1; i >= 0; i--) {
    placed[i] = Math.min(placed[i] ?? limit, limit);
    limit = (placed[i] ?? limit) - LABEL_GAP;
  }
  return placed;
}

export function savingsChart(
  series: Series,
  openingDay: IsoDate,
  through: IsoDate,
): SavingsChart {
  // 開幕の前の日を 0 として描き始める
  const from = addDays(openingDay, -1);
  const days = Math.max(1, daysBetween(from, through));
  const values = series.flatMap(({ points }) => points.map((p) => p.value));
  const high = Math.ceil((Math.max(0, ...values) + 1) / STEP) * STEP;
  const low = Math.floor((Math.min(0, ...values) - 1) / STEP) * STEP;
  const yOf = (value: number) =>
    CHART.top + ((high - value) / (high - low)) * (CHART.bottom - CHART.top);

  const ticks = [];
  for (let value = low; value <= high; value += STEP)
    ticks.push({
      y: yOf(value),
      text: savingsText(value),
      zero: value === 0,
    });

  const months = [];
  for (let day = 1; day <= days; day++) {
    const date = addDays(from, day);
    const x = xOfDay(day, days);
    if (date.endsWith("-01") && x < CHART.right - 8)
      months.push({ x, text: `${Number(date.slice(5, 7))}月` });
  }

  const ordered = readingAt(series, through);
  const labels = spread(ordered.map(({ value }) => yOf(value)));
  const lines = ordered.map(({ team, value }, index): ChartLine => {
    const points = series.find((each) => each.team === team)?.points ?? [];
    const path = [{ date: from, value: 0 }, ...points]
      .filter((point) => point.date <= through)
      .map((point, i) => {
        const x = xOfDay(daysBetween(from, point.date), days);
        return `${i === 0 ? "M" : "L"}${x.toFixed(1)} ${yOf(point.value).toFixed(1)}`;
      })
      .join("");
    return {
      team,
      path,
      last: value,
      endY: yOf(value),
      labelY: labels[index] ?? yOf(value),
      labelWidth: TEAMS[team].name.length * 10.5 + 10,
    };
  });
  return { from, days, ticks, months, lines };
}

/** 図の左の端を0、右の端を1としたときの位置から、なぞった日を出す。球団名の上では空 */
export function dayAt(ratio: number, days: number): number | null {
  const x = ratio * CHART.width;
  return x <= CHART.right + TOUCH_MARGIN ? dayOfX(x, days) : null;
}
