// 仕様: SCR-preseason, SCR-top
// 開幕前の順位予想と、今の順位を比べる

import type { Preseason, Standings } from "./site";
import type { League, TeamCode } from "./teams";

export interface RankGap {
  readonly team: TeamCode;
  readonly predicted: number;
  readonly actual: number;
  /** 予想より上にいる数。下なら負の数 */
  readonly up: number;
}

export interface LeagueGaps {
  readonly league: League;
  readonly rows: readonly RankGap[];
}

/** 順位表を出せないときは空の並び */
export function rankGaps(
  preseason: Pick<Preseason, "leagues">,
  standings: Standings | null,
): LeagueGaps[] {
  if (standings === null) return [];
  return preseason.leagues.map(({ league, teams }) => {
    const now = standings.leagues.find((each) => each.league === league);
    const ranks = now?.rows.map((row) => row.team) ?? [];
    return {
      league,
      rows: teams
        .map(({ team }, index) => {
          const predicted = index + 1;
          const actual = ranks.indexOf(team) + 1;
          return { team, predicted, actual, up: predicted - actual };
        })
        .filter((row) => row.actual > 0),
    };
  });
}

/** 順位がぴったりの球団の数 */
export function exactRanks(gaps: readonly LeagueGaps[]): number {
  return gaps.flatMap((gap) => gap.rows).filter((row) => row.up === 0).length;
}

/** 優勝を当てたリーグの数 */
export function championHits(gaps: readonly LeagueGaps[]): number {
  return gaps.filter((gap) =>
    gap.rows.some((row) => row.predicted === 1 && row.actual === 1),
  ).length;
}
