// 仕様: SCR-game, PRC-trouble
// 架空の見本。選手、成績、スコア、文は、どれも作り物。球団の名前だけは、札の色を見るために本物を使う

import { isDayGame } from "../../domain/dates";
import type {
  Batter,
  Game,
  IsoDate,
  Line,
  Material,
  Prediction,
  PredictionWriting,
  Result,
  ResultWriting,
  Score,
  Source,
} from "../../domain/site";

const NPB: readonly Source[] = ["npb"];
const line = (text: string, sources: readonly Source[] = NPB): Line => ({
  text,
  sources,
});
const pair = (home: number, visitor: number): Score => ({ home, visitor });

const batter = (
  name: string,
  hand: Batter["hand"],
  recentAverage: number,
  versusStarter: string,
  doubtful = false,
): Batter => ({ name, hand, recentAverage, versusStarter, doubtful });

const HOME_NINE = [
  batter("海原", "左", 0.312, "9打数2安打"),
  batter("雲井", "右", 0.205, "7打数1安打"),
  batter("夕凪", "左", 0.389, "8打数4安打"),
  batter("砂浜", "右", 0.263, "11打数3安打"),
  batter("オーロラ", "左", 0.176, "6打数0安打", true),
  batter("花笠", "右", 0.294, "3打数1安打"),
  batter("風待", "両", 0.25, "対戦なし"),
  batter("若竹", "左", 0.111, "4打数1安打"),
  batter("波止場", "右", 0.333, "5打数1安打"),
];
const VISITOR_NINE = [
  batter("朝霧", "右", 0.278, "8打数2安打"),
  batter("鉄橋", "左", 0.421, "10打数5安打"),
  batter("山彦", "右", 0.182, "9打数1安打"),
  batter("サンライズ", "右", 0.35, "11打数4安打"),
  batter("月影", "左", 0.231, "6打数1安打"),
  batter("石畳", "右", 0.2, "2打数0安打"),
  batter("白樺", "左", 0.304, "7打数2安打"),
  batter("霜柱", "右", 0.143, "対戦なし"),
  batter("渡し舟", "左", 0.267, "3打数1安打"),
];

const MATERIALS: readonly Material[] = [
  {
    label: "チームの力",
    kind: "base",
    inScore: true,
    runs: pair(3.42, 3.61),
    lead: "今季の1試合の得点を、リーグの平均に半分だけ寄せた数字",
    rows: [
      { label: "1試合の得点", home: "3.5", visitor: "3.9", better: "visitor" },
      { label: "1試合の失点", home: "3.2", visitor: "3.6", better: "home" },
    ],
    lineup: null,
    method: "今季の平均得点とリーグ平均の差を、半分だけ信じて足す",
    sources: NPB,
  },
  {
    label: "先発と相手打線",
    kind: "adjust",
    inScore: true,
    runs: pair(-0.12, -0.38),
    lead: "灯台が投げる回のぶんだけ、ビジターの得点が減る",
    rows: [
      { label: "防御率", home: "2.10", visitor: "3.45", better: "home" },
      { label: "投げた回", home: "42回", visitor: "31回", better: null },
      { label: "中何日", home: "6日", visitor: "6日", better: null },
    ],
    lineup: { home: HOME_NINE, visitor: VISITOR_NINE },
    method: "先発の力をリーグ平均と比べ、投げそうな回のぶんだけ得点を増減する",
    sources: NPB,
  },
  {
    label: "球場とホーム",
    kind: "adjust",
    inScore: true,
    runs: pair(0.1, -0.1),
    lead: "ホームのチームに0.2点ぶんの差を付ける。球場の差は小さい",
    rows: [
      {
        label: "ホームと敵地の成績",
        home: "9勝5敗",
        visitor: "6勝8敗",
        better: "home",
      },
    ],
    lineup: null,
    method: "ホームの差はどの試合も同じ。球場の点の入りやすさは両方に掛ける",
    sources: NPB,
  },
  {
    label: "欠場と代わり",
    kind: "adjust",
    inScore: true,
    runs: pair(-0.02, -0.01),
    lead: "どちらも主力の離脱はなく、差は付かない",
    rows: [],
    lineup: null,
    method: "休む選手と代わりに出る選手の、WAR の差から出す",
    sources: ["npb", "basement"],
  },
  {
    label: "今季の対戦",
    kind: "adjust",
    inScore: false,
    runs: pair(0, 0),
    lead: "今季はホームの4勝2敗。点数には入れず、理由を書くのに使う",
    rows: [
      { label: "対戦の勝敗", home: "4勝", visitor: "2勝", better: "home" },
      { label: "対戦の得点", home: "21点", visitor: "17点", better: "home" },
    ],
    lineup: null,
    method: "点数に入れない",
    sources: NPB,
  },
  {
    label: "最近の勢い",
    kind: "adjust",
    inScore: false,
    runs: pair(0, 0),
    lead: "直近10試合。次の試合の得点には影響が見えないので、点数に入れない",
    rows: [
      { label: "勝敗", home: "6勝4敗", visitor: "3勝7敗", better: "home" },
      { label: "得点", home: "38点", visitor: "29点", better: "home" },
    ],
    lineup: null,
    method: "点数に入れない",
    sources: NPB,
  },
];

const WRITING: PredictionWriting = {
  teaser: line("灯台はここ3試合で自責1。それでも鉄橋だけには打たれとる"),
  say: line("ほぼ五分やけど、ホームが1点差で勝つ"),
  reasons: [
    {
      favors: "home",
      title: "灯台が3試合で自責1",
      note: "相手の得点は、普段より0.38点減ると見た",
      sources: NPB,
    },
    {
      favors: "visitor",
      title: "鉄橋が灯台を打っとる",
      note: "今季10打数5安打。1人だけ別の世界におる",
      sources: NPB,
    },
    {
      favors: null,
      title: "リリーフは互角",
      note: "直近5試合の失点が、どっちも6点",
      sources: NPB,
    },
  ],
  sections: [
    {
      title: "灯台は3試合で1点しか取られてへん",
      body: "3試合で21回投げて自責1\n*防御率でいうと0.43*\nそら打線も黙るわ\n\n相手の先発の砂時計も悪くないんよ\nただ、6回を越えたとこで急に打たれる\n6回までは2点台、7回からは7点台や",
      figure: {
        kind: "line",
        title: "灯台の月ごとの防御率（低いほどいい）",
        points: [
          { label: "3月", value: 4.5, text: "4.50" },
          { label: "4月", value: 2.25, text: "2.25" },
          { label: "5月", value: 0.43, text: "0.43" },
        ],
      },
      sources: NPB,
    },
    {
      title: "打たれるとしたら、鉄橋だけ",
      body: "今日の9番までで、灯台との対戦が5打数より多いのは6人\nそのうち打率3割を超えとるんは鉄橋とサンライズ\n*鉄橋は10打数5安打*、もうお得意さんやん",
      figure: {
        kind: "hits",
        title: "今季の灯台との対戦",
        rows: [
          { label: "鉄橋", atBats: 10, hits: 5 },
          { label: "サンライズ", atBats: 11, hits: 4 },
          { label: "山彦", atBats: 9, hits: 1 },
        ],
        note: "本塁打は鉄橋の1本",
      },
      sources: NPB,
    },
    {
      title: "左の並びは、砂時計にはまる",
      body: "砂時計は右投げで、左に弱い\nホームは左が4人と両打ちが1人\nわざわざ並べてきたんやろなあ……知らんけど",
      figure: {
        kind: "bars",
        groups: [
          {
            title: "砂時計が打たれた率（今季）",
            rows: [
              {
                label: "左打者に",
                value: 0.288,
                text: ".288",
                highlight: true,
              },
              {
                label: "右打者に",
                value: 0.201,
                text: ".201",
                highlight: false,
              },
            ],
          },
          {
            title: "ホームの直近5試合の打率",
            rows: [
              { label: "左打者", value: 0.271, text: ".271", highlight: true },
              { label: "右打者", value: 0.236, text: ".236", highlight: false },
            ],
          },
        ],
      },
      sources: NPB,
    },
    {
      title: "土曜の1点差は、たまたまやと思う",
      body: "ホームは土曜の1点差で4勝0敗\n4試合やで。サイコロでも出るわ\n点数には入れてへん",
      figure: {
        kind: "stat",
        title: "ホームの、土曜の1点差の試合",
        value: "4勝0敗",
        note: "4試合だけの数字",
      },
      sources: NPB,
    },
  ],
  closing: line(
    "点の取り合いにはならん\n灯台が7回まで投げて、最後は左の誰かが1本打つ\nそう読んだ",
  ),
  risk: line(
    "灯台が鉄橋の前にランナーを2人ためたら、その時点でワイの予想は終わりや\n球数が100を超えるのが6回より早かったら、テレビ消してええ",
  ),
  stories: [
    {
      text: "先発の灯台は、2028年まで今日の相手にいた",
      links: [
        {
          name: "見本スポーツ",
          url: "https://sports.example.com/3",
          site: "sports.example.com",
        },
        {
          name: "見本新聞",
          url: "https://news.example.org/4",
          site: "news.example.org",
        },
      ],
    },
  ],
  fans: {
    home: line("灯台が投げる日は、9回まで安心して風呂入れるんやが？"),
    visitor: line("鉄橋が10打数5安打やぞ。1点差で負けるってどこの鉄橋の話や……"),
  },
};

const BASE: Omit<Prediction, "publishedAt"> = {
  score: pair(3, 2),
  chance: { home: 52, draw: 5, visitor: 43 },
  expected: pair(3.4, 3.1),
  odds: [
    { score: pair(3, 2), percent: 5.4 },
    { score: pair(2, 3), percent: 5.1 },
    { score: pair(2, 1), percent: 4.9 },
    { score: pair(4, 3), percent: 4.2 },
    { score: pair(3, 4), percent: 3.9 },
  ],
  bigMargin: 31,
  ownOdds: 5.4,
  reversedBy: [],
  swing: null,
  includesLastSeason: true,
  materials: MATERIALS,
  absences: [
    {
      side: "visitor",
      name: "霧笛",
      position: "投手",
      removedOn: "2031-04-30",
      reason: "右ひじの張り。全治2〜3週間の見込み",
      links: [
        {
          name: "見本スポーツ",
          url: "https://sports.example.com/1",
          site: "sports.example.com",
        },
        {
          name: "見本新聞",
          url: "https://news.example.org/2",
          site: "news.example.org",
        },
      ],
      sources: NPB,
    },
    {
      side: "home",
      name: "桟橋",
      position: "外野手",
      removedOn: "2031-05-01",
      reason: null,
      links: [],
      sources: NPB,
    },
  ],
  sabermetrics: {
    title: "WAR で見ると、先発はホーム、打線はビジター",
    asOf: "5月2日の時点",
    rows: [
      { label: "先発の WAR", home: "1.4", visitor: "0.6", better: "home" },
      { label: "先発の FIP", home: "2.61", visitor: "3.38", better: "home" },
      { label: "打線の WAR", home: "3.9", visitor: "5.2", better: "visitor" },
      { label: "wRC+", home: "98", visitor: "109", better: "visitor" },
    ],
    batting: [
      { name: "鉄橋", side: "visitor", runs: 5.2 },
      { name: "夕凪", side: "home", runs: 4.1 },
      { name: "サンライズ", side: "visitor", runs: 2.8 },
      { name: "砂浜", side: "home", runs: 0.9 },
      { name: "オーロラ", side: "home", runs: -1.7 },
      { name: "山彦", side: "visitor", runs: -2.6 },
    ],
    sources: ["basement"],
  },
  writing: WRITING,
};

type Basics = Pick<
  Game,
  "home" | "visitor" | "startsAt" | "park" | "starters"
> & { round: string };

/** 試合の前の形。文と数字は同じ見本を使い、違うところだけを渡す */
function game(
  date: IsoDate,
  { round, ...basics }: Basics,
  prediction: Partial<Prediction> | null,
): Game {
  return {
    ...basics,
    id: `${date}-${basics.home}-${basics.visitor}-${round}`,
    date,
    status: "scheduled",
    prediction: prediction && {
      ...BASE,
      publishedAt: `${date}T11:00`,
      ...prediction,
    },
    result: null,
  };
}

const EXCUSE: ResultWriting = {
  headline: line("打たれたんは鉄橋やなくて、山彦やった"),
  points: [
    { hit: true, label: "灯台は\n7回まで1点", sources: NPB },
    { hit: true, label: "左の並びは\n打った", sources: NPB },
    { hit: false, label: "山彦は\n眠ってへん", sources: NPB },
  ],
  body: line(
    "外したわ\n*9打数1安打の山彦に、8回に走者一掃を打たれた*\n\n灯台は7回まで1点で、そこまでは読みどおりやった\n鉄橋も4打数0安打や。気を付けろ言うた打者だけ抑えとる\n\n左の並びは砂時計から3点取った。そこは当てたんや\nでも相手が6点取ったら関係あらへん\n……明日は山彦の話から始めるわ",
  ),
  extra: {
    text: "山彦が打ったんは5球目のフォーク、138km\nええ球やったと思うで、あれは打った方がすごいわ",
    sources: ["npb", "sportsnavi"],
  },
  fans: {
    home: line("7回まで3-1やったやん。勝ってたやんけ。ああああああああ"),
    visitor: line("山彦が眠っとるって書いたの誰や。8回の3点、全部その山彦やぞ"),
  },
};

function finished(
  before: Game,
  score: Score,
  rest: Partial<Result> & { status?: "final" | "called" } = {},
): Game {
  const { status = "final", ...result } = rest;
  return {
    ...before,
    status,
    result: {
      updatedAt: `${before.date}T${isDayGame(before.startsAt) ? "18" : "22"}:00`,
      score,
      afterSeventh: null,
      lineupHits: pair(8, 9),
      writing: EXCUSE,
      ...result,
    },
  };
}

const NIGHT = "18:00";
const starters = (home: string, visitor: string) => ({ home, visitor });
const quiet = (text: string, say: string): PredictionWriting => ({
  ...WRITING,
  teaser: line(text),
  say: line(say),
});

/** その日の6試合の、朝の形 */
export function morningGames(date: IsoDate): Game[] {
  return [
    game(
      date,
      {
        home: "db",
        visitor: "t",
        round: "05",
        startsAt: NIGHT,
        park: "横浜",
        starters: starters("灯台", "砂時計"),
      },
      {},
    ),
    game(
      date,
      {
        home: "m",
        visitor: "f",
        round: "04",
        startsAt: "14:00",
        park: "ZOZOマリン",
        starters: starters("流木", "雪渓"),
      },
      {
        score: pair(3, 4),
        chance: { home: 49, draw: 5, visitor: 46 },
        ownOdds: 4.1,
        reversedBy: ["今季の対戦", "最近の勢い"],
        writing: quiet(
          "計算はホームがちょい上。それでも逆にした",
          "計算と逆にして、ビジターの1点差や",
        ),
      },
    ),
    game(
      date,
      {
        home: "g",
        visitor: "s",
        round: "05",
        startsAt: NIGHT,
        park: "東京ドーム",
        starters: starters("石灯籠", "夕立"),
      },
      { score: null, ownOdds: null, writing: null },
    ),
    game(
      date,
      {
        home: "c",
        visitor: "d",
        round: "06",
        startsAt: NIGHT,
        park: "マツダ",
        starters: { home: "帆柱", visitor: null },
      },
      null,
    ),
    game(
      date,
      {
        home: "h",
        visitor: "b",
        round: "04",
        startsAt: "14:00",
        park: "みずほペイペイ",
        starters: starters("稲光", "蜃気楼"),
      },
      {
        score: pair(7, 0),
        chance: { home: 63, draw: 4, visitor: 33 },
        expected: pair(4.4, 3.2),
        ownOdds: 0.9,
        swing: line(
          "稲光が3試合続けて7回を0点で終えとって、打線も得点が1位やから、0点に抑える大差に振った",
        ),
        writing: quiet(
          "稲光が21回連続で0点。今日もゼロや",
          "7-0。ワイは本気や",
        ),
      },
    ),
    game(
      date,
      {
        home: "e",
        visitor: "l",
        round: "05",
        startsAt: NIGHT,
        park: "楽天モバイル",
        starters: starters("樹氷", "麦畑"),
      },
      {
        score: pair(2, 2),
        chance: { home: 46, draw: 6, visitor: 48 },
        writing: quiet(
          "どっちも点を取る気がせえへん。引き分けや",
          "延長まで行って、決まらん",
        ),
      },
    ),
  ];
}

const at = (games: readonly Game[], index: number): Game => {
  const found = games[index];
  if (!found) throw new Error(`見本の試合がない: ${index}`);
  return found;
};

/** その日の6試合の、夜の形。終わった試合、続きのある試合、中止の試合が混ざる */
export function nightGames(date: IsoDate): Game[] {
  const games = morningGames(date);
  return [
    finished(at(games, 0), pair(3, 7), { afterSeventh: pair(3, 1) }),
    finished(at(games, 1), pair(1, 3)),
    finished(at(games, 2), pair(5, 4), { writing: null }),
    { ...at(games, 3), status: "cancelled" },
    finished(at(games, 4), pair(7, 0)),
    { ...at(games, 5), status: "suspended" },
  ];
}

/** 前の日の6試合。中止、ノーゲーム、コールド、文のない日を入れてある */
export function finishedGames(date: IsoDate): Game[] {
  const games = morningGames(date);
  const waiting = {
    ...at(games, 3),
    starters: starters("帆柱", "水車"),
    prediction: at(games, 0).prediction,
  };
  return [
    finished(at(games, 0), pair(3, 2)),
    { ...at(games, 1), status: "no_game" },
    finished(at(games, 2), pair(2, 6), { writing: null, lineupHits: null }),
    { ...waiting, status: "cancelled" },
    finished(at(games, 4), pair(1, 5), { status: "called" }),
    finished(at(games, 5), pair(0, 1)),
  ];
}

/** たまにしか起きない試合。ダブルヘッダー、予想のないまま終わった試合、結果がまだ入らない試合 */
export function rareGames(date: IsoDate, nextDate: IsoDate): Game[] {
  const games = morningGames(date);
  const second = (index: number, round: string): Game => ({
    ...at(games, index),
    id: `${at(games, index).id.slice(0, -2)}${round}`,
    startsAt: "20:30",
  });
  return [
    finished({ ...second(0, "06"), prediction: null }, pair(5, 4), {
      updatedAt: `${nextDate}T11:00`,
      lineupHits: null,
      writing: null,
    }),
    second(5, "06"),
  ];
}
