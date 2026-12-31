// 仕様: SCR-archive, PRC-scoring
// 過去の答え合わせの、並べ方、絞り込み、数え方

import { gameNumber, markOf, statusLabel, viewOf } from "./games";
import type { Mark } from "./score";
import type { Game, IsoDate, Score, Site } from "./site";
import type { TeamCode } from "./teams";

/** 一覧の1行。1シーズンで800試合を超えるので、出すものだけを持つ */
export interface ResultRow {
  readonly id: string;
  readonly date: IsoDate;
  readonly home: TeamCode;
  readonly visitor: TeamCode;
  /** ダブルヘッダーの何試合目か */
  readonly number: string | null;
  readonly mark: Mark | null;
  /** 採点しない試合の、印の代わりの言葉。例: 中止 */
  readonly label: string | null;
  readonly predicted: Score | null;
  readonly result: Score | null;
}

export interface Filter {
  readonly date: IsoDate | null;
  readonly team: TeamCode | null;
}

const yearOf = (date: IsoDate) => Number(date.slice(0, 4));

/** ページを作るシーズン。新しい年から並べる */
export function resultYears({
  games,
  season,
}: Pick<Site, "games" | "season">): number[] {
  return [
    ...new Set([season.year, ...games.map((game) => yearOf(game.date))]),
  ].sort((a, b) => b - a);
}

/** 1シーズンの分だけを、試合前の試合を除いて、新しい日から並べる */
export function resultRows(all: readonly Game[], year: number): ResultRow[] {
  const games = all.filter((game) => yearOf(game.date) === year);
  return games
    .filter((game) => !["before", "waiting"].includes(viewOf(game)))
    .map((game): ResultRow => {
      const mark = markOf(game);
      return {
        id: game.id,
        date: game.date,
        home: game.home,
        visitor: game.visitor,
        number: gameNumber(game, games),
        mark,
        label:
          mark !== null
            ? null
            : viewOf(game) === "after"
              ? "採点なし"
              : statusLabel(game),
        predicted: game.prediction?.score ?? null,
        result: game.result?.score ?? null,
      };
    })
    .sort((a, b) => b.date.localeCompare(a.date) || a.id.localeCompare(b.id));
}

export function filterRows(
  rows: readonly ResultRow[],
  { date, team }: Filter,
): ResultRow[] {
  return rows.filter(
    (row) =>
      (date === null || row.date === date) &&
      (team === null || row.home === team || row.visitor === team),
  );
}

export function groupByDate(
  rows: readonly ResultRow[],
): { date: IsoDate; rows: ResultRow[] }[] {
  const groups = new Map<IsoDate, ResultRow[]>();
  for (const row of rows)
    groups.set(row.date, [...(groups.get(row.date) ?? []), row]);
  return [...groups].map(([date, list]) => ({ date, rows: list }));
}

export interface Tally {
  readonly counts: Readonly<Record<Mark, number>>;
  /** 勝敗が当たった割合（%）。採点した試合がなければ空 */
  readonly rate: number | null;
}

export function tally(rows: readonly ResultRow[]): Tally {
  const count = (mark: Mark) => rows.filter((row) => row.mark === mark).length;
  const counts = { "◎": count("◎"), "○": count("○"), "×": count("×") };
  const hits = counts["◎"] + counts["○"];
  const total = hits + counts["×"];
  return {
    counts,
    rate: total === 0 ? null : Math.round((hits / total) * 100),
  };
}
