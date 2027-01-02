// 仕様: PRC-stop, PRC-pitches, SCR-common
// 取得元の、画面に出す名前と住所

import type { Source } from "./site";

interface Origin {
  readonly name: string;
  readonly url: string;
}

export const ORIGINS: Record<Source, Origin> = {
  npb: { name: "NPB公式サイト", url: "https://npb.jp/" },
  basement: { name: "BASEMENT", url: "https://npbbasement.com/" },
  sportsnavi: {
    name: "スポーツナビ",
    url: "https://baseball.yahoo.co.jp/npb/",
  },
};
