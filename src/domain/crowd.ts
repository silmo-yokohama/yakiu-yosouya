// 仕様: SCR-top
// 観客席の人の並び。同じ色の人を1本の線にまとめ、HTML を小さくする

const ROWS = 6;
const SEATS = 46;
const COLORS = [
  "#f7c600",
  "#f07f2e",
  "#1769b5",
  "#d7263d",
  "#1b8f5a",
  "#5fa8e0",
  "#ffd84a",
  "#4db0e0",
  "#26345c",
  "#8a1538",
  "#1f3f8f",
  "#3a3a3a",
];

export const CROWD_VIEW = "0 -120 780 270";

export const CROWD: readonly { color: string; d: string }[] = COLORS.map(
  (color, index) => {
    const seats: string[] = [];
    for (let row = 0; row < ROWS; row++)
      for (let seat = 0; seat < SEATS; seat++) {
        if ((seat * 7 + row * 5) % COLORS.length !== index) continue;
        const x = seat * 17 + (row % 2 === 0 ? 0 : 8);
        // 客席は、まん中が低い弓なりに並ぶ
        const y = Math.round(52 + row * 17 - ((x - 390) / 390) ** 2 * 26);
        seats.push(`M${x} ${y}h0`);
      }
    return { color, d: seats.join("") };
  },
);
