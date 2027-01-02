// 仕様: SCR-fans
import { expect, test } from "vitest";

import { ADDRESS } from "./address";
import { OWN_PICTURES } from "./own-pictures";
import { OWN, PLACED } from "./pictures";
import type { Pictures } from "./pictures";

const listed = (pictures: Pictures) => [
  ...Object.values(pictures.faces),
  ...Object.values(pictures.caps),
  ...Object.values(pictures.front),
  pictures.seer,
  pictures.seerHood,
];

test("自分で描いた絵の一覧にある絵は、どれも書き出すファイルがある", () => {
  const files = new Set([...OWN_PICTURES.keys()].map(ADDRESS.picture));
  expect(listed(OWN).filter((address) => !files.has(address))).toEqual([]);
});

test("素材の絵は、組み立てで書き出さない名前で指す", () => {
  const files = new Set([...OWN_PICTURES.keys()].map(ADDRESS.picture));
  expect(listed(PLACED).filter((address) => files.has(address))).toEqual([]);
});

test("フッターに、使っている素材の番号を全部出す", () => {
  expect(PLACED.credit.match(/nc\d+/g)).toHaveLength(9);
});
