// 仕様: SCR-fans, SCR-charts
// 設計: DAT-games
// 球団の記号、短い名前、色。記号、短い名前、リーグと、その呼び名は batch/yakiu/domain/teams.py と同じ（test_teams.py が確かめる）

export type League = "central" | "pacific";

export interface Team {
  readonly name: string;
  readonly league: League;
  /** 球団名の札、棒、帽子に使う色 */
  readonly color: string;
  /** その色の上に置く字の色 */
  readonly ink: string;
}

const DARK = "#22304e";
const LIGHT = "#ffffff";

export const TEAMS = {
  t: { name: "阪神", league: "central", color: "#ffd23f", ink: DARK },
  g: { name: "巨人", league: "central", color: "#f58233", ink: DARK },
  db: { name: "DeNA", league: "central", color: "#1769b5", ink: LIGHT },
  c: { name: "広島", league: "central", color: "#d3252c", ink: LIGHT },
  s: { name: "ヤクルト", league: "central", color: "#0b7a51", ink: LIGHT },
  d: { name: "中日", league: "central", color: "#7cc0f0", ink: DARK },
  h: { name: "ソフトバンク", league: "pacific", color: "#f6d51f", ink: DARK },
  f: { name: "日本ハム", league: "pacific", color: "#56b3da", ink: DARK },
  b: { name: "オリックス", league: "pacific", color: "#80632a", ink: LIGHT },
  e: { name: "楽天", league: "pacific", color: "#8a1c39", ink: LIGHT },
  l: { name: "西武", league: "pacific", color: "#24427a", ink: LIGHT },
  m: { name: "ロッテ", league: "pacific", color: "#33383f", ink: LIGHT },
} as const satisfies Record<string, Team>;

export type TeamCode = keyof typeof TEAMS;

export const TEAM_CODES = Object.keys(TEAMS) as TeamCode[];

export const LEAGUES: readonly League[] = ["central", "pacific"];

export const LEAGUE_NAMES: Record<League, string> = {
  central: "セ・リーグ",
  pacific: "パ・リーグ",
};
