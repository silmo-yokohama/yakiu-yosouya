// 仕様: SCR-fans
// 設計: ARC-pages
// 自分で描いたメガホンの絵。素材の絵をやめるよう言われたら、これに替える

import type { Face } from "./faces";
import { FACES } from "./faces";
import { TEAMS, TEAM_CODES } from "./teams";

const LINE = "#22304e";
const stroke = (width: number) =>
  `fill="none" stroke="${LINE}" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round"`;
const svg = (viewBox: string, body: string) =>
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${viewBox}">${body}</svg>\n`;

/** 顔と帽子を重ねるので、どちらもこの大きさで描く */
const HEAD = "-7 0 114 100";

const CONE = `<path d="M36 26H64L86 84Q50 100 14 84Z" fill="#fff6dc" stroke="${LINE}" stroke-width="4" stroke-linejoin="round"/><path d="M17 77Q50 92 83 77" ${stroke(3)}/>`;

const eyes = (left: string, right = left) =>
  `<g transform="translate(38 52)">${left}</g><g transform="translate(62 52)">${right}</g>`;
const DOT = `<circle r="4" fill="${LINE}"/>`;
const ARC_UP = `<path d="M-6 2Q0 -6 6 2" ${stroke(3.5)}/>`;
const mouth = (d: string) => `<path d="${d}" ${stroke(3.5)}/>`;
const OPEN_MOUTH = `<path d="M40 64H60Q58 78 50 78T40 64Z" fill="#c5301c" stroke="${LINE}" stroke-width="3" stroke-linejoin="round"/>`;
const flame = `<path d="M-5 5Q-8 -3 -2 -10Q0 -5 3 -8Q8 0 5 5Z" fill="#e5432f" stroke="${LINE}" stroke-width="2" stroke-linejoin="round"/>`;
const tear = (x: number) =>
  `<path d="M${x} 58q-5 8 0 10q5 -2 0 -10Z" fill="#56b3da" stroke="${LINE}" stroke-width="1.5"/>`;

const FACE_PARTS: Record<Face, string> = {
  fire: eyes(flame) + OPEN_MOUTH,
  smile: eyes(ARC_UP) + mouth("M40 65Q50 75 60 65"),
  doubt:
    eyes(
      `<path d="M-7 -3H7" ${stroke(3.5)}/><circle cy="1" r="3" fill="${LINE}"/>`,
    ) + mouth("M43 69H57"),
  blank:
    eyes(`<circle r="6.5" fill="#fff" stroke="${LINE}" stroke-width="3"/>`) +
    `<ellipse cx="50" cy="70" rx="7" ry="8" fill="${LINE}"/>`,
  pale:
    `<path d="M37 30H63L69 46H31Z" fill="#7cc0f0" opacity=".8"/>` +
    eyes(DOT) +
    mouth("M40 70q5 -6 10 0t10 0"),
  cry: eyes(DOT) + tear(33) + tear(67) + mouth("M42 73Q50 64 58 73"),
  closed: eyes(`<path d="M-6 0H6" ${stroke(3.5)}/>`) + mouth("M45 69H55"),
  angry:
    eyes(
      `<path d="M-7 -8L6 -3" ${stroke(3.5)}/>${DOT}`,
      `<path d="M7 -8L-6 -3" ${stroke(3.5)}/>${DOT}`,
    ) + mouth("M41 72Q50 64 59 72"),
};

const cap = (color: string) =>
  `<path d="M27 34Q28 8 50 8T73 34Z" fill="${color}" stroke="${LINE}" stroke-width="4" stroke-linejoin="round"/><path d="M27 34H84Q90 34 88 40Q56 35 27 40Z" fill="${color}" stroke="${LINE}" stroke-width="4" stroke-linejoin="round"/><circle cx="50" cy="8" r="3" fill="${LINE}"/>`;

const hood = `<path d="M24 40Q24 6 50 6T76 40Q50 26 24 40Z" fill="#5b3f8f" stroke="${LINE}" stroke-width="4" stroke-linejoin="round"/><path d="M50 14l3 6 6 1-4 5 1 6-6-3-6 3 1-6-4-5 6-1Z" fill="#ffd23f"/>`;

const seer = `<path d="M22 196Q26 108 60 104H92Q128 108 132 196Z" fill="#5b3f8f" stroke="${LINE}" stroke-width="5" stroke-linejoin="round"/><path d="M58 106L76 134L94 106" fill="#ffd23f" stroke="${LINE}" stroke-width="4" stroke-linejoin="round"/><g transform="translate(21 6) scale(1.12)">${CONE}${FACE_PARTS.smile}${hood}</g><circle cx="77" cy="170" r="24" fill="#d8f0fb" stroke="${LINE}" stroke-width="5"/><path d="M64 164q3 -10 13 -11" ${stroke(4)}/><path d="M50 196H104L98 184H56Z" fill="#d9935a" stroke="${LINE}" stroke-width="4" stroke-linejoin="round"/><path d="M34 150Q44 166 54 168M120 150Q110 166 100 168" ${stroke(6)}/>`;

/** 絵の名前と SVG の組。pages がファイルとして書き出す */
export const OWN_PICTURES: ReadonlyMap<string, string> = new Map([
  ...FACES.map(
    (face) => [`face-${face}`, svg(HEAD, CONE + FACE_PARTS[face])] as const,
  ),
  ...TEAM_CODES.map(
    (team) => [`cap-${team}`, svg(HEAD, cap(TEAMS[team].color))] as const,
  ),
  ["hood", svg(HEAD, hood)] as const,
  ["seer", svg("0 0 154 200", seer)] as const,
]);
