// 仕様: SCR-game, PRC-lineup
// 予想スタメンの並べ方と、本番と合った人数の文

import type { Batter, Game, Pair, Prediction, Score, Side } from "./site";
import { TEAMS } from "./teams";

/** 予想スタメン。予想がないか、選べるだけの記録がどちらのチームにもなければ空 */
export function lineupOf(
  prediction: Prediction | null,
): Pair<readonly Batter[]> | null {
  const lineup = prediction?.materials.find((x) => x.lineup)?.lineup;
  return lineup && lineup.home.length + lineup.visitor.length > 0
    ? lineup
    : null;
}

/** 予想スタメンのうち、本番でも先発した人数の文。予測できなかったチームは「0人」とせず、文に入れない */
export function lineupHitsText(
  game: Pick<Game, Side>,
  lineup: Pair<readonly Batter[]>,
  hits: Score,
): string {
  const each = (["home", "visitor"] as const)
    .filter((side) => lineup[side].length > 0)
    .map(
      (side) =>
        `${TEAMS[game[side]].name}が${lineup[side].length}人中${hits[side]}人`,
    );
  return `本番でも先発したのは、${each.join("、")}`;
}

/** 表の行。片方のチームの選手が少なくても、もう片方は全員を出す */
export function lineupRows(
  lineup: Pair<readonly Batter[]>,
): (readonly [Batter | undefined, Batter | undefined])[] {
  return Array.from(
    { length: Math.max(lineup.home.length, lineup.visitor.length) },
    (_, index) => [lineup.home[index], lineup.visitor[index]],
  );
}
