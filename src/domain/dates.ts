// 仕様: SCR-common, SCR-top, PRC-results
// 日付の数え方と書き方。今の時刻は読まず、いつも引数で受け取る

import type { IsoDate, IsoMinute, Site, Standings } from "./site";

const DAY_MS = 86_400_000;
const WEEKDAYS = ["日", "月", "火", "水", "木", "金", "土"];
/** この時刻より前に始まる試合をデイゲームとする（PRC-results） */
const NIGHT_GAME_HOUR = 16;

const parse = (date: string) => new Date(`${date.slice(0, 10)}T00:00:00Z`);

export function daysBetween(from: IsoDate, to: IsoDate): number {
  return Math.round((parse(to).getTime() - parse(from).getTime()) / DAY_MS);
}

export function addDays(date: IsoDate, days: number): IsoDate {
  return new Date(parse(date).getTime() + days * DAY_MS)
    .toISOString()
    .slice(0, 10);
}

/** 例: 5月3日 */
export function monthDay(date: string): string {
  const day = parse(date);
  return `${day.getUTCMonth() + 1}月${day.getUTCDate()}日`;
}

/** 例: 5月3日（土） */
export function monthDayWeek(date: string): string {
  return `${monthDay(date)}（${WEEKDAYS[parse(date).getUTCDay()]}）`;
}

/** 時刻の呼び名が変わる境目（SCR-common の「時刻の書き方」）。遅いほうから当てはめる */
const HOURS_OF_DAY = [
  { from: 19, name: "夜", minus: 12 },
  { from: 16, name: "夕方", minus: 12 },
  { from: 13, name: "昼", minus: 12 },
  { from: 12, name: "昼", minus: 0 },
  { from: 1, name: "朝", minus: 0 },
  { from: 0, name: "夜", minus: 0 },
] as const;

/** 例: 朝11時、昼12時30分、夜10時、夜0時5分 */
export function clock(at: IsoMinute): string {
  const hour = Number(at.slice(11, 13));
  const minute = Number(at.slice(14, 16));
  const part = HOURS_OF_DAY.find((each) => hour >= each.from);
  const shown = `${part?.name ?? ""}${hour - (part?.minus ?? 0)}時`;
  return minute === 0 ? shown : `${shown}${minute}分`;
}

/** 夕方の回で答え合わせをする試合か */
export function isDayGame(startsAt: string): boolean {
  return Number(startsAt.split(":")[0]) < NIGHT_GAME_HOUR;
}

/** 答え合わせが出る予定の時刻 */
export function answerTime(startsAt: string): string {
  return isDayGame(startsAt) ? "夕方6時" : "夜10時";
}

/** 更新した時刻。試合の日と違う日なら、日付も付ける。例: 5月4日の朝11時 */
export function updateTime(at: IsoMinute, gameDate: IsoDate): string {
  return at.slice(0, 10) === gameDate
    ? clock(at)
    : `${monthDay(at)}の${clock(at)}`;
}

/** before は開幕の前の日まで、season は開幕から、after は公式戦の最後の日の結果が順位表に入ってから */
export type Phase = "before" | "season" | "after";

export function phaseOf({
  today,
  season,
  standings,
}: Pick<Site, "today" | "season"> & {
  readonly standings: Pick<Standings, "through"> | null;
}): Phase {
  if (today < season.openingDay) return "before";
  const { finishedOn } = season;
  if (finishedOn === null) return "season";
  // 順位表を止めているときは、日付だけで決める
  const finished = standings
    ? standings.through >= finishedOn
    : today > finishedOn;
  return finished ? "after" : "season";
}
