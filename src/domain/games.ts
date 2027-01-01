// 仕様: SCR-common, SCR-top, SCR-game, PRC-trouble, PRC-scoring
// 1試合を、いまどの見え方で出すか

import { answerTime } from "./dates";
import { grade, winner } from "./score";
import type { Mark } from "./score";
import type { Game, IsoDate, Result, Score, Site } from "./site";
import { TEAMS } from "./teams";

/**
 * waiting   先発の発表待ち。予想を出さない
 * before    試合前。予想を出す
 * after     結果と答え合わせを出す
 * off       中止かノーゲーム。予想を残し、採点しない
 * suspended 続きあり。終わるまで採点しない
 * withheld  終わったが、結果の数字を出せない
 */
export type GameView =
  "waiting" | "before" | "after" | "off" | "suspended" | "withheld";

export function viewOf(game: Game): GameView {
  switch (game.status) {
    case "cancelled":
    case "no_game":
      return "off";
    case "suspended":
      return "suspended";
    case "final":
    case "called":
      return game.result === null ? "withheld" : "after";
    case "scheduled":
      return game.prediction === null ? "waiting" : "before";
  }
}

const LABELS: Record<Game["status"], string | null> = {
  scheduled: null,
  final: "試合終了",
  called: "コールド",
  cancelled: "中止",
  no_game: "ノーゲーム",
  suspended: "続きあり",
};

/** 試合の札に付ける言葉。試合前は空 */
export function statusLabel(game: Game): string | null {
  return LABELS[game.status];
}

/** 試合のページの板の見出し。終わり方か、予想を残しているわけを添える */
export function boardKicker(game: Game): string {
  const label = statusLabel(game);
  if (finalOf(game))
    return game.status === "called" ? `試合の結果（${label}）` : "試合の結果";
  return label === null ? "AIの予想" : `${label}。下は試合前の予想`;
}

/** 試合の日が過ぎたのに、結果がまだ入っていない */
export function isOverdue(game: Game, today: IsoDate): boolean {
  return game.status === "scheduled" && game.date < today;
}
const OVERDUE_LABEL = "結果を確認中";

/** 試合の札に付ける、いまの状態。これからの試合は空 */
export function stateLabel(game: Game, today: IsoDate): string | null {
  return statusLabel(game) ?? (isOverdue(game, today) ? OVERDUE_LABEL : null);
}

/** 答え合わせがまだの試合に、いつ出るかを書く。予想のない試合と、終わった試合は空 */
export function answerNote(game: Game, today: IsoDate): string | null {
  if (isOverdue(game, today)) return OVERDUE_LABEL;
  return viewOf(game) === "before"
    ? `答え合わせは${answerTime(game.startsAt)}`
    : null;
}

/** ダブルヘッダーの何試合目か。例: 第1試合。1日1試合なら空 */
export function gameNumber(game: Game, games: readonly Game[]): string | null {
  const same = games
    .filter(
      (each) =>
        each.date === game.date &&
        each.home === game.home &&
        each.visitor === game.visitor,
    )
    .sort(
      (a, b) =>
        a.startsAt.localeCompare(b.startsAt) || a.id.localeCompare(b.id),
    );
  return same.length < 2
    ? null
    : `第${same.findIndex((each) => each.id === game.id) + 1}試合`;
}

/** 答え合わせに使う結果。終わっていない試合と、数字を出せない試合は空 */
export function finalOf(game: Game): Result | null {
  return viewOf(game) === "after" ? game.result : null;
}

/** 採点の印。採点しない試合と、予想のスコアがない試合は空 */
export function markOf(game: Game): Mark | null {
  const predicted = game.prediction?.score;
  const result = finalOf(game);
  return predicted && result ? grade(predicted, result.score) : null;
}

/** 印の代わりに出す言葉。採点した試合と、まだ始まっていない試合は空 */
export function unmarkedLabel(game: Game, today: IsoDate): string | null {
  if (markOf(game) !== null) return null;
  if (finalOf(game)) return "採点なし";
  return stateLabel(game, today);
}

/** 印の色。外れだけを分ける */
export function markTone(mark: Mark): "hit" | "miss" {
  return mark === "×" ? "miss" : "hit";
}

/** 外れたときだけ、答え合わせを「言い訳」と呼ぶ */
export function answerName(mark: Mark | null): string {
  return mark === "×" ? "言い訳" : "答え合わせ";
}

export function verdict(mark: Mark): string {
  return {
    "◎": "勝敗もスコアも当たり",
    "○": "勝敗は当たり、スコアは外れ",
    "×": "勝敗もスコアも外れ",
  }[mark];
}

export function winnerText(
  game: Pick<Game, "home" | "visitor">,
  score: Score,
): string {
  const side = winner(score);
  return side === null ? "引き分け" : `${TEAMS[game[side]].name}の勝ち`;
}

export function matchName(game: Pick<Game, "home" | "visitor">): string {
  return `${TEAMS[game.home].name}対${TEAMS[game.visitor].name}`;
}

export interface Board {
  /** 出している試合の日。試合のない日は、前の日のまま */
  readonly date: IsoDate | null;
  readonly games: readonly Game[];
  /** 前の試合の日の採点。答え合わせに変わったら外す */
  readonly previous: readonly Game[];
  /** 答え合わせに変わったか。1試合でも結果が出たか、待つ試合がもうないとき */
  readonly answered: boolean;
}

/** トップの試合の板に出すもの */
export function boardOf(
  site: Pick<Site, "games" | "today"> & {
    readonly season: Pick<Site["season"], "openingDay">;
  },
): Board {
  const days = [...new Set(site.games.map((game) => game.date))]
    .filter((date) => site.season.openingDay <= date && date <= site.today)
    .sort();
  const on = (date: IsoDate | undefined) =>
    site.games.filter((game) => game.date === date);
  const date = days.at(-1);
  const games = on(date);
  const views = games.map(viewOf);
  const answered =
    views.includes("after") ||
    (views.length > 0 &&
      !views.some((view) => view === "before" || view === "waiting"));
  return {
    date: date ?? null,
    games,
    previous: answered ? [] : on(days.at(-2)),
    answered,
  };
}
