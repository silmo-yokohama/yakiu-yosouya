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

/** 予想か順位表を出せないときは空の並び */
export function rankGaps(
  preseason: Pick<Preseason, "leagues"> | null,
  standings: Standings | null,
): LeagueGaps[] {
  if (preseason === null || standings === null) return [];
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

export interface RankSummary {
  /** 比べた球団の数と、そのうち順位がぴったりの数 */
  readonly teams: number;
  readonly exact: number;
  /** 比べたリーグの数と、そのうち優勝を当てた数 */
  readonly leagues: number;
  readonly champions: number;
}

export function rankSummary(gaps: readonly LeagueGaps[]): RankSummary {
  const rows = gaps.flatMap((gap) => gap.rows);
  return {
    teams: rows.length,
    exact: rows.filter((row) => row.up === 0).length,
    leagues: gaps.length,
    champions: rows.filter((row) => row.predicted === 1 && row.actual === 1)
      .length,
  };
}

/** ずれの書き方と色。例: 2つ上 */
export function gapView(up: number): {
  text: string;
  tone: "hit" | "up" | "miss";
} {
  if (up === 0) return { text: "ぴったり", tone: "hit" };
  return up > 0
    ? { text: `${up}つ上`, tone: "up" }
    : { text: `${-up}つ下`, tone: "miss" };
}
