// 仕様: SCR-fans
// 点差から表情を選ぶ。AI には選ばせない

import { finalOf } from "./games";
import { grade, marginError } from "./score";
import type { Game, Score, Side } from "./site";

/** 炎目、笑顔、ジト目、白目、青ざめ、泣き顔、目とじ、怒り */
export const FACES = [
  "fire",
  "smile",
  "doubt",
  "blank",
  "pale",
  "cry",
  "closed",
  "angry",
] as const;

export type Face = (typeof FACES)[number];

/** SCR-fans の「4点差以上」 */
const BIG_MARGIN = 4;
/** SCR-fans の「ずれが2点以内」と「3点から5点」の上の端 */
const SMALL_ERROR = 2;
const MIDDLE_ERROR = 5;
/** 順位の動きが大きいと見る幅（SCR-fans の順位予想の表） */
const BIG_MOVE = 3;

const other = (side: Side): Side => (side === "home" ? "visitor" : "home");
const margin = (score: Score, side: Side) => score[side] - score[other(side)];

/** 試合前の、予想のスコアへの顔 */
export function fanFaceBefore(predicted: Score, side: Side): Face {
  const lead = margin(predicted, side);
  if (lead >= BIG_MARGIN) return "fire";
  if (lead > 0) return "smile";
  return lead < 0 ? "doubt" : "closed";
}

/** 試合後の、結果のスコアへの顔 */
export function fanFaceAfter(
  result: Score,
  afterSeventh: Score | null,
  side: Side,
): Face {
  const lead = margin(result, side);
  if (lead === 0) return "doubt";
  if (lead >= BIG_MARGIN) return "fire";
  if (lead > 0) return "smile";
  const collapsed =
    lead <= -BIG_MARGIN &&
    afterSeventh !== null &&
    margin(afterSeventh, side) >= 0;
  if (result[side] === 0 || collapsed) return "blank";
  return lead <= -BIG_MARGIN ? "pale" : "cry";
}

/** 試合の今の見え方に合わせた顔。予想も結果も出せないときは空 */
export function fanFace(game: Game, side: Side): Face | null {
  const result = finalOf(game);
  if (result) return fanFaceAfter(result.score, result.afterSeventh, side);
  const predicted = game.prediction?.score;
  return predicted ? fanFaceBefore(predicted, side) : null;
}

/** 答え合わせに出る予想屋の顔。採点しない試合は、結果を空で渡す */
export function seerFace(predicted: Score, result: Score | null): Face {
  if (result === null) return "closed";
  const mark = grade(predicted, result);
  if (mark === "◎") return "fire";
  if (mark === "○") return "smile";
  const error = marginError(predicted, result);
  if (error <= SMALL_ERROR) return "cry";
  return error <= MIDDLE_ERROR ? "angry" : "blank";
}

/** 開幕前の順位予想への顔。前の年の順位から、いくつ動くと予想したかで決める */
export function preseasonFace(rank: number, lastRank: number | null): Face {
  const up = lastRank === null ? 0 : lastRank - rank;
  if (up >= BIG_MOVE) return "fire";
  if (up > 0) return "smile";
  if (up === 0) return "doubt";
  return up <= -BIG_MOVE ? "pale" : "cry";
}
