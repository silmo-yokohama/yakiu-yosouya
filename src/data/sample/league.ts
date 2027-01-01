// 仕様: SCR-top, PRC-standings
// 架空の見本。順位表と貯金。勝ち負けは決まった式で作った作り物で、本物の記録ではない

import { addDays } from "../../domain/dates";
import type {
  IsoDate,
  LeagueStandings,
  Outcome,
  Standings,
} from "../../domain/site";
import { LEAGUES, TEAM_CODES, TEAMS } from "../../domain/teams";
import type { League, TeamCode } from "../../domain/teams";

/** 6球団の総当たりの組。5日で1まわりする */
const ROUNDS = [
  [0, 5, 1, 4, 2, 3],
  [5, 3, 4, 2, 0, 1],
  [1, 5, 2, 0, 3, 4],
  [5, 4, 0, 3, 1, 2],
  [2, 5, 3, 1, 4, 0],
];

const COMMENTS: Record<League, string> = {
  central:
    "上の2つが直近10試合で7勝ずつ\n3位から下は団子やから、来週には並びが変わっとるやろ",
  pacific:
    "首位が5連勝で抜け出しかけとる\n言うてもまだ5月や、ワイは信用してへん",
};

function outcomes(league: League, days: number): Map<TeamCode, Outcome[]> {
  const teams = TEAM_CODES.filter((code) => TEAMS[code].league === league);
  const played = new Map(teams.map((team) => [team, [] as Outcome[]]));
  const shift = league === "central" ? 0 : 17;
  for (let day = 0; day < days; day++) {
    const round = ROUNDS[day % ROUNDS.length] ?? [];
    for (let i = 0; i < round.length; i += 2) {
      const [a, b] = [round[i] ?? 0, round[i + 1] ?? 0];
      const roll =
        (day * 37 + shift * (day + 3) + a * 11 + b * 23 + (day % 7) * a * 5) %
        100;
      const edge = 50 + (b - a) * 5;
      const result: [Outcome, Outcome] =
        roll === 44
          ? ["draw", "draw"]
          : roll < edge
            ? ["win", "loss"]
            : ["loss", "win"];
      played.get(teams[a] ?? "t")?.push(result[0]);
      played.get(teams[b] ?? "t")?.push(result[1]);
    }
  }
  return played;
}

function leagueStandings(
  league: League,
  openingDay: IsoDate,
  days: number,
  through: IsoDate,
): LeagueStandings {
  const count = (list: readonly Outcome[], what: Outcome) =>
    list.filter((each) => each === what).length;
  const played = [...outcomes(league, days)].map(([team, list]) => ({
    team,
    list,
    wins: count(list, "win"),
    losses: count(list, "loss"),
    draws: count(list, "draw"),
  }));
  const rate = (row: { wins: number; losses: number }) =>
    row.wins / Math.max(1, row.wins + row.losses);
  const rows = played.toSorted((a, b) => rate(b) - rate(a));
  const top = rows[0];
  return {
    league,
    rows: rows.map(({ team, list, wins, losses, draws }) => ({
      team,
      wins,
      losses,
      draws,
      gap: top ? (top.wins - wins + losses - top.losses) / 2 : 0,
      recent: list.slice(-5),
    })),
    comment: { text: COMMENTS[league], writtenOn: through, sources: ["npb"] },
    savings: played.map(({ team, list }) => ({
      team,
      points: list.map((_, day) => ({
        date: addDays(openingDay, day),
        value:
          count(list.slice(0, day + 1), "win") -
          count(list.slice(0, day + 1), "loss"),
      })),
    })),
  };
}

export function sampleStandings(openingDay: IsoDate, days: number): Standings {
  const through = addDays(openingDay, days - 1);
  return {
    through,
    sources: ["npb"],
    leagues: LEAGUES.map((league) =>
      leagueStandings(league, openingDay, days, through),
    ),
  };
}
