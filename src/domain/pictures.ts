// 仕様: SCR-fans
// 設計: ARC-pages
// キャラクターの絵の一覧。差し替えるときは、ここだけを直す。
// 素材の絵は公開リポジトリに入れず、S3 の pictures/ に置いてここから指す。
// 素材の絵をやめるときは、PICTURES を OWN に替える

import { ADDRESS } from "./address";
import { FACES } from "./faces";
import type { Face } from "./faces";
import { TEAM_CODES } from "./teams";
import type { TeamCode } from "./teams";

interface Size {
  readonly width: number;
  readonly height: number;
}

export interface Pictures {
  /** 顔。帽子とかぶり物は、同じ大きさの絵を上に重ねる */
  readonly faces: Readonly<Record<Face, string>>;
  readonly caps: Readonly<Record<TeamCode, string>>;
  readonly seerHood: string;
  /** 帽子よりも上に重ねるもの。つばに隠れる炎など */
  readonly front: Readonly<Partial<Record<Face, string>>>;
  /** 顔、帽子、かぶり物の絵の大きさ */
  readonly headSize: Size;
  /** 占い師の格好をした予想屋の全身 */
  readonly seer: string;
  readonly seerSize: Size;
  /** フッターに出す、絵の出どころ */
  readonly credit: string;
}

const listOf = <K extends string>(
  prefix: string,
  keys: readonly K[],
  address: (name: string) => string,
) =>
  Object.fromEntries(
    keys.map((key) => [key, address(`${prefix}-${key}`)]),
  ) as Record<K, string>;

/** 自分で描いたメガホンの絵 */
export const OWN: Pictures = {
  faces: listOf("face", FACES, ADDRESS.picture),
  caps: listOf("cap", TEAM_CODES, ADDRESS.picture),
  seerHood: ADDRESS.picture("hood"),
  front: {},
  headSize: { width: 114, height: 100 },
  seer: ADDRESS.picture("seer"),
  seerSize: { width: 154, height: 200 },
  credit: "キャラクターの絵: このサイトで描いたもの",
};

/** 使っている素材の番号。配布元の決まりで、ページに出す */
const MATERIALS = [
  "nc364280",
  "nc302828",
  "nc200171",
  "nc302449",
  "nc304436",
  "nc303026",
  "nc306237",
  "nc200176",
  "nc200174",
];

/** S3 に手で置いた、素材の絵 */
export const PLACED: Pictures = {
  faces: listOf("face", FACES, ADDRESS.placedPicture),
  caps: listOf("cap", TEAM_CODES, ADDRESS.placedPicture),
  seerHood: ADDRESS.placedPicture("hood"),
  front: { fire: ADDRESS.placedPicture("flames") },
  headSize: { width: 300, height: 304 },
  seer: ADDRESS.placedPicture("seer"),
  seerSize: { width: 480, height: 715 },
  credit: `キャラクターの絵: ニコニ・コモンズの素材に帽子や衣装を重ねています（${MATERIALS.join("、")}）`,
};

/** いま画面に出す絵 */
export const PICTURES: Pictures = PLACED;
