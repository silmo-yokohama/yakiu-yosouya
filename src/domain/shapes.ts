// 仕様: SCR-charts, SCR-game, SCR-preseason
// 図の長さと濃さ。どれも表示のための数で、予想の計算には使わない

import { share } from "./format";
import { winner } from "./score";
import type { Pair, Prediction, Score } from "./site";
import type { TeamCode } from "./teams";

/** 棒の横に数字を置くので、いちばん長い棒でも欄の全部は使わない（%） */
const LONGEST_BAR = 72;
const LONGEST_ODDS = 66;
const LONGEST_MINUS = 59;
/** 0から右の欄は、左の欄の1.7倍の幅。同じ1点が同じ長さになるように割る */
const PLUS_COLUMN = 1.7;

/** 0から右へのばす棒の長さ（%） */
export function barLength(value: number, max: number): number {
  return (share(value, max) * LONGEST_BAR) / 100;
}

/** 0から左右にのばす棒の長さ（%） */
export function divergingLength(value: number, all: readonly number[]): number {
  const max = Math.max(0, ...all.map(Math.abs));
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
  const max = Math.max(0, ...odds.map((each) => each.percent));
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

/** 順位の割合の升の濃さ（0から1）と、白い字のほうが読めるか */
export function finishShade(percent: number): {
  opacity: number;
  dark: boolean;
} {
  return { opacity: Math.min(1, 0.06 + percent * 0.0125), dark: percent >= 50 };
}

/** 直近の打率を赤くする境目 */
const HOT_AVERAGE = 0.35;
export const isHot = (average: number) => average >= HOT_AVERAGE;
