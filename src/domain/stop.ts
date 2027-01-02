// 仕様: PRC-stop, SCR-game
// 設計: ARC-guards, DAT-switches
// 止めた取得元の数字を、ページを組み立てる前にデータから外す。
// 画面の部品は、あるものだけを出す。止まっているかどうかは、ここでしか見ない

import type {
  Game,
  Prediction,
  PredictionWriting,
  Preseason,
  PreseasonTeam,
  Result,
  ResultWriting,
  Site,
  Source,
  Sourced,
  Switches,
  WrittenGame,
  WrittenPrediction,
  WrittenPredictionWriting,
  WrittenResult,
  WrittenResultWriting,
  WrittenSite,
} from "./site";

const SOURCES: readonly Source[] = ["npb", "basement", "sportsnavi"];
/** 止めても、ページで断らない取得元。なくても予想と答え合わせがそろう補いなので、欠けたことを知らせない */
const SUPPLEMENTS: readonly Source[] = ["sportsnavi"];

/** スイッチの値がないもの、読めなかったものは、止まっている側に倒す */
export function stoppedSources(switches: Partial<Switches> | null): Source[] {
  return SOURCES.filter((source) => switches?.[source] !== true);
}

export function withoutStopped(
  site: WrittenSite,
  stopped: readonly Source[],
): Site {
  const ok = (item: Sourced) =>
    !item.sources.some((source) => stopped.includes(source));
  const keep = <T extends Sourced>(item: T | null): T | null =>
    item !== null && ok(item) ? item : null;
  const npb = !stopped.includes("npb");
  const basement = !stopped.includes("basement");

  const predictionWriting = (
    w: WrittenPredictionWriting,
  ): PredictionWriting => ({
    teaser: keep(w.teaser),
    say: keep(w.say),
    reasons: w.reasons.filter(ok),
    sections: w.sections.filter(ok),
    closing: keep(w.closing),
    risk: keep(w.risk),
    stories: w.stories ?? [],
    fans: { home: keep(w.fans.home), visitor: keep(w.fans.visitor) },
  });

  const prediction = (p: WrittenPrediction): Prediction => {
    const materials = p.materials.filter(ok);
    const whole = materials.length === p.materials.length;
    const removed = p.materials.filter((m) => !ok(m)).map((m) => m.label);
    return {
      ...p,
      materials,
      absences: (p.absences ?? []).filter(ok),
      // 並んだ材料を足しても合わない合計は出さない
      expected: whole ? p.expected : null,
      reversedBy: p.reversedBy.filter((label) => !removed.includes(label)),
      swing: keep(p.swing),
      sabermetrics: keep(p.sabermetrics),
      writing: p.writing && predictionWriting(p.writing),
    };
  };

  const resultWriting = (w: WrittenResultWriting): ResultWriting => ({
    headline: keep(w.headline),
    points: w.points.filter(ok),
    body: keep(w.body),
    extra: keep(w.extra ?? null),
    fans: { home: keep(w.fans.home), visitor: keep(w.fans.visitor) },
  });
  const result = (r: WrittenResult): Result => ({
    ...r,
    writing: r.writing && resultWriting(r.writing),
  });

  const game = (g: WrittenGame): Game => ({
    ...g,
    starters: npb ? g.starters : { home: null, visitor: null },
    prediction: g.prediction && prediction(g.prediction),
    result: npb && g.result ? result(g.result) : null,
  });

  const team = (t: PreseasonTeam): PreseasonTeam => ({
    ...t,
    lastRank: npb ? t.lastRank : null,
    factors: {
      base: npb ? t.factors.base : null,
      farm: npb ? t.factors.farm : null,
      moves: basement ? t.factors.moves : null,
      age: basement ? t.factors.age : null,
      dh: basement ? t.factors.dh : null,
    },
    reason: keep(t.reason),
    keyPlayer: keep(t.keyPlayer),
    openings: npb ? t.openings : null,
    fan: keep(t.fan),
  });

  const preseason = (p: Preseason): Preseason => ({
    ...p,
    leagues: p.leagues.map((each) => ({
      ...each,
      teams: each.teams.map(team),
      comment: keep(each.comment),
    })),
    method: p.method.filter(ok),
    trial: keep(p.trial),
    finalExcuse: keep(p.finalExcuse),
  });

  const standings = keep(site.standings);
  return {
    ...site,
    stopped: stopped.filter((source) => !SUPPLEMENTS.includes(source)),
    games: site.games.map(game),
    standings: standings && {
      ...standings,
      leagues: standings.leagues.map((each) => ({
        ...each,
        comment: keep(each.comment),
      })),
    },
    preseason: site.preseason && preseason(site.preseason),
  };
}
