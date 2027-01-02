// 仕様: SCR-top, SCR-game, SCR-preseason, PRC-stop, PRC-trouble
// 設計: ARC-pages, DAT-games
// 組み立てに渡すデータの形。数字はどれも batch が計算を終えたもので、画面では足し引きし直さない

import type { League, TeamCode } from "./teams";

/** 日本の日付。例: 2031-05-03 */
export type IsoDate = string;
/** 日本の時刻まで。例: 2031-05-03T11:00 */
export type IsoMinute = string;

/** 止めるスイッチのある取得元（DAT-switches） */
export type Source = "npb" | "basement" | "sportsnavi";

export type Side = "home" | "visitor";

export interface Pair<T> {
  readonly home: T;
  readonly visitor: T;
}

export type Score = Pair<number>;

/** 取得元の数字を使っているもの。その取得元を止めると、丸ごと消える */
export interface Sourced {
  readonly sources: readonly Source[];
}

/** 予想屋かファンの文。改行はそのまま出し、理屈や言い訳の段落では、*で囲んだ所* に黄色を引く。HTML としては扱わない */
export interface Line extends Sourced {
  readonly text: string;
}

export type GameStatus =
  "scheduled" | "final" | "called" | "cancelled" | "no_game" | "suspended";

export interface Batter {
  readonly name: string;
  /** 取得元で分からない選手は空 */
  readonly hand: "左" | "右" | "両" | null;
  /** 直近5試合の打率。打数がなければ空 */
  readonly recentAverage: number | null;
  /** 今日の相手先発との成績。例: 9打数2安打 */
  readonly versusStarter: string;
  /** 前の試合を途中で退いた選手 */
  readonly doubtful: boolean;
}

export interface CompareRow {
  readonly label: string;
  readonly home: string;
  readonly visitor: string;
  /** 数字がよいほう。比べられないときは空 */
  readonly better: Side | null;
}

export interface Material extends Sourced {
  readonly label: string;
  /** base は1試合の得点そのもの、adjust はそこからの増減 */
  readonly kind: "base" | "adjust";
  /** 点数に入れない材料は、理由と接戦の決め手にだけ使う（PRC-estimate） */
  readonly inScore: boolean;
  readonly runs: Score;
  readonly lead: string;
  readonly rows: readonly CompareRow[];
  readonly lineup: Pair<readonly Batter[]> | null;
  readonly method: string;
}

export interface BarRow {
  readonly label: string;
  /** 0以上。負の数がある図は line を選ぶ */
  readonly value: number;
  readonly text: string;
  readonly highlight: boolean;
}

/** 図の種類。数字はプログラムが入れ、AI はどの材料の図を使うかを選ぶ（SCR-charts） */
export type Figure =
  | {
      readonly kind: "bars";
      readonly groups: readonly {
        readonly title: string;
        readonly rows: readonly BarRow[];
      }[];
    }
  | {
      readonly kind: "hits";
      readonly title: string;
      readonly rows: readonly {
        readonly label: string;
        readonly atBats: number;
        readonly hits: number;
      }[];
      readonly note: string;
    }
  | {
      readonly kind: "line";
      readonly title: string;
      readonly points: readonly {
        readonly label: string;
        readonly value: number;
        readonly text: string;
      }[];
    }
  | {
      readonly kind: "record";
      readonly title: string;
      readonly rows: readonly {
        readonly label: string;
        readonly wins: number;
        readonly losses: number;
        readonly draws: number;
      }[];
    }
  | {
      readonly kind: "stat";
      readonly title: string;
      readonly value: string;
      readonly note: string;
    };

export interface Reason extends Sourced {
  /** 有利になるほう。互角なら空 */
  readonly favors: Side | null;
  readonly title: string;
  readonly note: string;
}

export interface Section extends Sourced {
  readonly title: string;
  readonly body: string;
  readonly figure: Figure | null;
}

/** AI が書いた試合前の文。使えない日や、数字の合わない日は丸ごと空になる（PRC-trouble） */
export interface PredictionWriting {
  readonly teaser: Line | null;
  readonly say: Line | null;
  readonly reasons: readonly Reason[];
  readonly sections: readonly Section[];
  readonly closing: Line | null;
  readonly risk: Line | null;
  /** 文に使った因縁と、報道の出典 */
  readonly stories: readonly {
    readonly text: string;
    readonly links: readonly SourceLink[];
  }[];
  readonly fans: Pair<Line | null>;
}

/** BASEMENT の指標の表 */
export interface Sabermetrics extends Sourced {
  readonly title: string;
  /** いつの数字か。例: 5月2日の時点 */
  readonly asOf: string;
  readonly rows: readonly CompareRow[];
  readonly batting: readonly {
    readonly name: string;
    readonly side: Side;
    readonly runs: number;
  }[];
}

export interface ScoreOdds {
  readonly score: Score;
  readonly percent: number;
}

/** 報道の出典。name は AI が書いた報道の名前、site は住所から取った入口の名前 */
export interface SourceLink {
  readonly name: string;
  readonly url: string;
  readonly site: string;
}

/** 抜けた選手。名前と日付は公示、理由は報道から（PRC-notes） */
export interface Absence extends Sourced {
  readonly side: Side;
  readonly name: string;
  readonly position: string;
  readonly removedOn: IsoDate;
  /** 分からなければ空 */
  readonly reason: string | null;
  /** 理由の出典 */
  readonly links: readonly SourceLink[];
}

export interface Prediction {
  readonly publishedAt: IsoMinute;
  /** AI が決めたスコア。AI が使えない日は空 */
  readonly score: Score | null;
  /** 勝つ確率と引き分けの確率（%） */
  readonly chance: Score & { readonly draw: number };
  readonly expected: Score | null;
  /** 出やすい順の上位5つ。AI の予想が入らないこともある */
  readonly odds: readonly ScoreOdds[];
  /** 4点差以上つく確率（%） */
  readonly bigMargin: number;
  /** AI の予想のスコアが出る確率（%） */
  readonly ownOdds: number | null;
  /** 計算と逆の勝敗にしたときに使った材料。逆にしていなければ空 */
  readonly reversedBy: readonly string[];
  /** スコアを振ったわけ。振っていなければ空 */
  readonly swing: Line | null;
  readonly includesLastSeason: boolean;
  readonly materials: readonly Material[];
  /** 直近に抜けた選手 */
  readonly absences: readonly Absence[];
  readonly sabermetrics: Sabermetrics | null;
  readonly writing: PredictionWriting | null;
}

export interface CheckPoint extends Sourced {
  readonly hit: boolean;
  readonly label: string;
}

/** AI が書いた試合後の文。数字の合わない日は丸ごと空になる（PRC-results） */
export interface ResultWriting {
  readonly headline: Line | null;
  readonly points: readonly CheckPoint[];
  readonly body: Line | null;
  /** スポーツナビの1球ごとの記録を使った、おまけの一言 */
  readonly extra: Line | null;
  readonly fans: Pair<Line | null>;
}

export interface Result {
  readonly updatedAt: IsoMinute;
  readonly score: Score;
  /** 7回を終えたときの得点。7回まで進まなかった試合は空 */
  readonly afterSeventh: Score | null;
  /** 予測したスタメンのうち、本番でも先発した人数 */
  readonly lineupHits: Score | null;
  readonly writing: ResultWriting | null;
}

export interface Game {
  readonly id: string;
  readonly date: IsoDate;
  /** 始まる時刻。例: 18:00 */
  readonly startsAt: string;
  readonly park: string;
  readonly home: TeamCode;
  readonly visitor: TeamCode;
  readonly status: GameStatus;
  readonly starters: Pair<string | null>;
  /** 先発の発表を待っている試合は空 */
  readonly prediction: Prediction | null;
  readonly result: Result | null;
}

export type Outcome = "win" | "loss" | "draw";

export interface StandingRow {
  readonly team: TeamCode;
  readonly wins: number;
  readonly losses: number;
  readonly draws: number;
  /** 首位との差 */
  readonly gap: number;
  /** 古い順の直近5試合 */
  readonly recent: readonly Outcome[];
}

export interface SavingsPoint {
  readonly date: IsoDate;
  readonly value: number;
}

export interface DatedLine extends Line {
  readonly writtenOn: IsoDate;
}

export interface LeagueStandings {
  readonly league: League;
  /** 順位の順 */
  readonly rows: readonly StandingRow[];
  readonly comment: DatedLine | null;
  readonly savings: readonly {
    readonly team: TeamCode;
    readonly points: readonly SavingsPoint[];
  }[];
}

export interface Standings extends Sourced {
  /** どの日の試合までか */
  readonly through: IsoDate;
  readonly leagues: readonly LeagueStandings[];
}

/** 何勝ぶん足し引きしたか。当てはまらない観点は空（PRC-preseason） */
export interface PreseasonFactors {
  readonly base: number | null;
  readonly moves: number | null;
  readonly age: number | null;
  readonly dh: number | null;
  readonly farm: number | null;
}

export interface PreseasonTeam {
  readonly team: TeamCode;
  readonly wins: number;
  readonly losses: number;
  readonly lastRank: number | null;
  /** 1位から6位になる割合（%） */
  readonly finish: readonly number[];
  readonly factors: PreseasonFactors;
  readonly reason: Line | null;
  readonly keyPlayer:
    | (Sourced & {
        readonly name: string;
        readonly why: string;
        readonly effect: string;
      })
    | null;
  /** 支配下の空きの人数 */
  readonly openings: number | null;
  readonly fan: Line | null;
}

export interface Preseason {
  readonly publishedOn: IsoDate;
  readonly leagues: readonly {
    readonly league: League;
    /** 予想の順位の順 */
    readonly teams: readonly PreseasonTeam[];
    /** 開幕のあとの、予想屋のひとこと */
    readonly comment: DatedLine | null;
  }[];
  /** 足し方のわけ */
  readonly method: readonly (Sourced & {
    readonly title: string;
    readonly body: string;
  })[];
  /** 過去の年で試した当たり具合 */
  readonly trial:
    | (Sourced & {
        readonly lead: string;
        readonly closing: string;
        readonly leagues: readonly {
          readonly league: League;
          readonly rows: readonly {
            readonly team: TeamCode;
            readonly actual: number;
          }[];
        }[];
      })
    | null;
  /** 全日程が終わったあとの、いちばん外した球団への言い訳 */
  readonly finalExcuse: (Line & { readonly team: TeamCode }) | null;
}

export interface Season {
  readonly year: number;
  readonly openingDay: IsoDate;
  /** 公式戦の最後の日。まだ決まらないうちは空 */
  readonly finishedOn: IsoDate | null;
}

/** 取得元ごとの、止めるスイッチの値。true なら出してよい */
export type Switches = Readonly<Record<Source, boolean>>;

export interface Site {
  /** 全部のページの上に出す断り。架空の見本や、試しに書かせた予想のときに入れる */
  readonly notice: string | null;
  /** 組み立てた日。日付で変わる所は、全部これで決める */
  readonly today: IsoDate;
  readonly season: Season;
  readonly games: readonly Game[];
  readonly standings: Standings | null;
  /** まだ公開していないときは空 */
  readonly preseason: Preseason | null;
  readonly stopped: readonly Source[];
}

/** 書き出したデータの形。あとから足した項目は、前に書き出したものにはない */
export interface WrittenSite extends Omit<Site, "stopped" | "games"> {
  readonly games: readonly WrittenGame[];
}
export interface WrittenGame extends Omit<Game, "prediction" | "result"> {
  readonly prediction: WrittenPrediction | null;
  readonly result: WrittenResult | null;
}
export interface WrittenResult extends Omit<Result, "writing"> {
  readonly writing: WrittenResultWriting | null;
}
export type WrittenResultWriting = Omit<ResultWriting, "extra"> &
  Partial<Pick<ResultWriting, "extra">>;
export interface WrittenPrediction
  extends
    Omit<Prediction, "absences" | "writing">,
    Partial<Pick<Prediction, "absences">> {
  readonly writing: WrittenPredictionWriting | null;
}
export type WrittenPredictionWriting = Omit<PredictionWriting, "stories"> &
  Partial<Pick<PredictionWriting, "stories">>;
