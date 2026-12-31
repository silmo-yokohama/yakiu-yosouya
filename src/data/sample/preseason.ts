// 仕様: SCR-preseason
// 架空の見本。順位、勝敗、割合、選手、文は、どれも作り物

import type {
  DatedLine,
  IsoDate,
  Preseason,
  PreseasonTeam,
} from "../../domain/site";
import { LEAGUES } from "../../domain/teams";
import type { League, TeamCode } from "../../domain/teams";

const ORDER: Record<League, readonly TeamCode[]> = {
  central: ["db", "t", "g", "c", "d", "s"],
  pacific: ["f", "h", "m", "l", "b", "e"],
};
const LAST_RANKS = [3, 1, 2, 6, 5, 4];
const WINS = [78, 75, 71, 69, 66, 61];
const FINISH = [
  [36, 26, 18, 11, 6, 3],
  [27, 25, 20, 14, 9, 5],
  [16, 19, 21, 19, 15, 10],
  [11, 14, 18, 21, 20, 16],
  [7, 10, 14, 20, 25, 24],
  [3, 6, 9, 15, 25, 42],
];
const PLAYERS = [
  "灯台",
  "鉄橋",
  "石灯籠",
  "帆柱",
  "水車",
  "夕立",
  "雪渓",
  "稲光",
  "流木",
  "麦畑",
  "蜃気楼",
  "樹氷",
];
const FANS = [
  "1位て書いてあるやん。もう優勝パレードの場所取り行ってくるわ",
  "2位？ 27%で1位やのに？ この予想屋なんもわかっとらんわ",
  "まあ3位ならCSあるし……いや、よう考えたら悔しいな",
  "去年6位から4位やぞ。2つも上がるんやから実質優勝や",
  "5位が一番コメントに困るんよ。上も下も見えてまうから",
  "42%で最下位ってなんや。58%は最下位ちゃうってことやろ",
];

function team(code: TeamCode, index: number, league: League): PreseasonTeam {
  const wins = WINS[index] ?? 70;
  const up = (70 - index * 4) / 20;
  return {
    team: code,
    wins,
    losses: 140 - wins,
    lastRank: LAST_RANKS[index] ?? null,
    finish: FINISH[index] ?? [],
    factors: {
      base: 5.2 - index * 2.1,
      moves: up - 2.4,
      age: 0.6 - index * 0.2,
      dh: league === "central" ? 0.5 - index * 0.2 : null,
      farm: index % 2 === 0 ? 0.7 : -0.4,
    },
    reason: {
      text: "去年の得失点を見たら、順位ほどの差はなかったんよ\n*そこに新しい先発が1枚入った*\n\n心配なんは年齢や\n主力の3人が34歳を超えとって、ここで少し引いとる",
      sources: ["npb", "basement"],
    },
    keyPlayer: {
      name: PLAYERS[index + (league === "central" ? 0 : 6)] ?? "灯台",
      why: "去年は後半だけで2桁勝った。頭から投げたらどうなるか、まだ誰も見てへん",
      effect:
        "良い年なら2.1勝増えて、優勝は8ポイント、3位以内は11ポイント上がる",
      sources: ["basement"],
    },
    openings: 2 + index * 2,
    fan: { text: FANS[index] ?? "", sources: [] },
  };
}

/** after を渡すと、開幕のあとのひとことが付く */
export function samplePreseason(
  publishedOn: IsoDate,
  after: { writtenOn: IsoDate; finished: boolean } | null,
): Preseason {
  const comment = (text: string): DatedLine | null =>
    after && { text, writtenOn: after.writtenOn, sources: ["npb"] };
  return {
    publishedOn,
    leagues: LEAGUES.map((league) => ({
      league,
      teams: ORDER[league].map((code, index) => team(code, index, league)),
      comment: comment(
        league === "central"
          ? "2つはぴったりや。残りは隣どうしが入れかわっただけやろ。……だけやんな？"
          : "上のほうは言うたとおりや。下のほうは、見んといてくれ",
      ),
    })),
    method: [
      {
        title: "監督が代わったぶんは、足しも引きもしてへん",
        body: "前の年の強さをそろえて比べたら、代えた球団と代えへんかった球団の差はほとんどなかった（見本の文）",
        sources: [],
      },
      {
        title: "出入りと年齢は、半分だけ足した",
        body: "信じすぎると、外したときに両方いっぺんに外れるからな（見本の文）",
        sources: [],
      },
    ],
    trial: {
      lead: "前の年の得点と失点だけで次の年を予想すると、こうなった（見本の数字）",
      closing:
        "優勝が当たるのは2回に1回、順位がぴったり合うのは4回に1回くらいや",
      leagues: LEAGUES.map((league) => ({
        league,
        rows: ORDER[league].map((code, index) => ({
          team: code,
          actual: [1, 3, 2, 4, 6, 5][index] ?? 0,
        })),
      })),
      sources: ["npb"],
    },
    finalExcuse: after?.finished
      ? {
          team: "e",
          text: "いちばん外したんはここや\n*二軍の強さを、もっと信じとけばよかった*\n若手が5人いっぺんに出てくるとは思わんやん",
          sources: ["npb"],
        }
      : null,
  };
}
