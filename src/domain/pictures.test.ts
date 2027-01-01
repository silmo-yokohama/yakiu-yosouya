// 仕様: SCR-fans
import { expect, test } from "vitest";

import { ADDRESS } from "./address";
import { OWN_PICTURES } from "./own-pictures";
import { PICTURES } from "./pictures";

test("一覧にある絵は、どれも書き出すファイルがある", () => {
  const files = new Set([...OWN_PICTURES.keys()].map(ADDRESS.picture));
  const listed = [
    ...Object.values(PICTURES.faces),
    ...Object.values(PICTURES.caps),
    PICTURES.seer,
    PICTURES.seerHood,
  ];
  expect(listed.filter((address) => !files.has(address))).toEqual([]);
});
