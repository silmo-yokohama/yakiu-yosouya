// 仕様: SCR-fans
// 設計: ARC-pages
// キャラクターの絵の一覧。差し替えるときは、ここだけを直す。
// いま並んでいるのは自分で描いたメガホンの絵。素材の絵は公開リポジトリに入れず、S3 に置いてここから指す

import { ADDRESS } from "./address";
import { FACES } from "./faces";
import type { Face } from "./faces";
import { TEAM_CODES } from "./teams";
import type { TeamCode } from "./teams";

const listOf = <K extends string>(prefix: string, keys: readonly K[]) =>
  Object.fromEntries(
    keys.map((key) => [key, ADDRESS.picture(`${prefix}-${key}`)]),
  ) as Record<K, string>;

export interface Pictures {
  /** 顔。帽子とかぶり物は、同じ大きさの絵を上に重ねる */
  readonly faces: Readonly<Record<Face, string>>;
  readonly caps: Readonly<Record<TeamCode, string>>;
  readonly seerHood: string;
  /** 占い師の格好をした予想屋の全身 */
  readonly seer: string;
  /** フッターに出す、絵の出どころ */
  readonly credit: string;
}

export const PICTURES: Pictures = {
  faces: listOf("face", FACES),
  caps: listOf("cap", TEAM_CODES),
  seerHood: ADDRESS.picture("hood"),
  seer: ADDRESS.picture("seer"),
  credit: "キャラクターの絵: このサイトで描いたもの",
};
