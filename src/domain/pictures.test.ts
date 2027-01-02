// 仕様: SCR-fans, SCR-common
import { expect, test } from "vitest";

import { ADDRESS } from "./address";
import { OWN_PICTURES } from "./own-pictures";
import { addressesOf, layersOf, MATERIALS, OWN, PLACED } from "./pictures";

const files = new Set([...OWN_PICTURES.keys()].map(ADDRESS.picture));

test("自分で描いた絵の一覧にある絵は、どれも書き出すファイルがある", () => {
  expect(addressesOf(OWN).filter((x) => !files.has(x))).toEqual([]);
});

test("素材の絵は、組み立てで書き出さない名前で指す", () => {
  expect(addressesOf(PLACED).filter((x) => files.has(x))).toEqual([]);
});

test("フッターの出どころに、使っている素材の番号を重ならずに全部出す", () => {
  expect(PLACED.credit.match(/nc\d+/g)).toEqual(MATERIALS);
  expect(new Set(MATERIALS).size).toBe(MATERIALS.length);
});

test("ファンは顔の上に球団の帽子、予想屋はかぶり物を重ねる", () => {
  expect(layersOf(PLACED, "smile", "t")).toEqual([
    PLACED.faces.smile,
    PLACED.caps.t,
  ]);
  expect(layersOf(PLACED, "smile")).toEqual([
    PLACED.faces.smile,
    PLACED.seerHood,
  ]);
});

test("目の炎は、帽子のつばに隠れないよう、いちばん上に重ねる", () => {
  expect(layersOf(PLACED, "fire", "t")).toEqual([
    PLACED.faces.fire,
    PLACED.caps.t,
    PLACED.front.fire,
  ]);
});
