// 仕様: SCR-charts, SCR-game, SCR-preseason
// 図の長さと濃さ。どれも表示のための数で、予想の計算には使わない

import { share } from "./format";
import { winner } from "./score";
import type { Figure, Pair, Prediction, Score } from "./site";
import type { TeamCode } from "./teams";

/** 棒の横に数字を置くので、いちばん長い棒でも欄の全部は使わない（%） */
const LONGEST_BAR = 72;
const LONGEST_ODDS = 66;
const LONGEST_MINUS = 59;
/** 0から右の欄は、左の欄の1.7倍の幅。同じ1点が同じ長さになるように割る */
const PLUS_COLUMN = 1.7;

/** 長さをそろえる元の、いちばん大きい値。負の数と空の並びでは0 */
export function longest(values: readonly number[]): number {
  return Math.max(0, ...values);
}

/** 0から右へのばす棒の長さ（%） */
export function barLength(value: number, max: number): number {
  return (share(value, max) * LONGEST_BAR) / 100;
}

/** 0から左右にのばす棒の長さ（%） */
export function divergingLength(value: number, all: readonly number[]): number {
  const max = longest(all.map(Math.abs));
  const length = (share(Math.abs(value), max) * LONGEST_MINUS) / 100;
  return value < 0 ? length : length / PLUS_COLUMN;
}

export interface OddsRow {
  readonly score: Score;
  readonly percent: number;
  /** 勝つほう。引き分けは空 */
  readonly winning: TeamCode | null;
  readonly length: number;
  /** AI の予想の行 */
  readonly ours: boolean;
}

export function oddsRows(
  teams: Pair<TeamCode>,
  { odds, score: own }: Pick<Prediction, "odds" | "score">,
): OddsRow[] {
  const max = longest(odds.map((each) => each.percent));
  return odds.map(({ score, percent }) => {
    const side = winner(score);
    return {
      score,
      percent,
      winning: side && teams[side],
      length: (share(percent, max) * LONGEST_ODDS) / 100,
      ours: own?.home === score.home && own.visitor === score.visitor,
    };
  });
}

/** 順位の割合の升の濃さ（%）と、白い字のほうが読めるか */
export function finishShade(percent: number): {
  percent: number;
  dark: boolean;
} {
  return { percent: Math.min(100, 6 + percent * 1.25), dark: percent >= 50 };
}

/** 直近の打率を赤くする境目 */
const HOT_AVERAGE = 0.35;
export const isHot = (average: number) => average >= HOT_AVERAGE;

/** 同じ図の棒を、どの組でも同じ目盛りでそろえるための最大値 */
export function figureMax(figure: Figure): number {
  return figure.kind === "bars"
    ? longest(figure.groups.flatMap((group) => group.rows.map((r) => r.value)))
    : 0;
}
