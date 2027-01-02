// 仕様: SCR-top, SCR-game, PRC-stop, PRC-trouble
// 架空の見本。見たい場面を選んで、1回ぶんの組み立てのデータを作る

import { daysBetween } from "../../domain/dates";
import type { Game, IsoDate, Site, Switches } from "../../domain/site";
import { finishedGames, morningGames, nightGames, rareGames } from "./games";
import { sampleStandings } from "./league";
import { samplePreseason } from "./preseason";

/**
 * spring  開幕の前        opening 開幕の日の朝
 * morning 朝11時の回      night   夜10時の回
 * offday  試合のない日    after   シーズンが終わったあと
 * stopped NPB公式の数字を止めた日
 */
export const SCENES = [
  "spring",
  "opening",
  "morning",
  "night",
  "offday",
  "after",
  "stopped",
] as const;
export type Scene = (typeof SCENES)[number];

const OPENING: IsoDate = "2031-03-28";
const PRESEASON_DAY: IsoDate = "2031-03-15";
const BEFORE: IsoDate = "2031-05-02";
const TODAY: IsoDate = "2031-05-03";
const LAST_DAY: IsoDate = "2031-08-17";

export interface Loaded {
  readonly site: Omit<Site, "stopped">;
  readonly switches: Switches;
}

interface Setting {
  readonly today: IsoDate;
  readonly games: readonly Game[];
  /** どの日までの順位表か。開幕の前は空 */
  readonly through: IsoDate | null;
  readonly finished?: boolean;
}

const morning: Setting = {
  today: TODAY,
  games: [...finishedGames(BEFORE), ...morningGames(TODAY)],
  through: BEFORE,
};
const night: Setting = {
  today: TODAY,
  games: [...finishedGames(BEFORE), ...nightGames(TODAY)],
  through: TODAY,
};

const SETTINGS: Record<Scene, Setting> = {
  // 毎日の予想の見本として、試しに動かした1試合だけを持つ
  spring: {
    today: "2031-03-17",
    games: morningGames("2031-03-14").slice(0, 1),
    through: null,
  },
  opening: { today: OPENING, games: morningGames(OPENING), through: null },
  morning,
  night,
  // ダブルヘッダーなど、めったにない試合も入れてある
  offday: {
    ...night,
    today: "2031-05-05",
    games: [...night.games, ...rareGames(TODAY, "2031-05-04")],
  },
  after: {
    today: "2031-08-20",
    games: [...finishedGames("2031-08-16"), ...nightGames(LAST_DAY)],
    through: LAST_DAY,
    finished: true,
  },
  stopped: night,
};

export function sampleSite(scene: Scene): Loaded {
  const { today, games, through, finished = false } = SETTINGS[scene];
  return {
    site: {
      notice: "架空の見本です。中身は全部作り物です",
      today,
      season: {
        year: 2031,
        openingDay: OPENING,
        finishedOn: finished ? LAST_DAY : null,
      },
      games,
      standings:
        through === null
          ? null
          : sampleStandings(OPENING, daysBetween(OPENING, through) + 1),
      preseason: samplePreseason(
        PRESEASON_DAY,
        through === null ? null : { writtenOn: through, finished },
      ),
    },
    switches: { npb: scene !== "stopped", basement: true, sportsnavi: true },
  };
}
