// 仕様: SCR-game
// 設計: ARC-guards
// 予想屋の文を、ただの文字として分ける。HTML にはしない

export interface Piece {
  readonly text: string;
  readonly marked: boolean;
}

/** *で囲んだ所* に黄色を引く。閉じていない * は、そのままの文字として出す */
export function pieces(text: string): Piece[] {
  return text
    .split(/(\*[^*]+\*)/)
    .filter((part) => part !== "")
    .map((part) =>
      /^\*[^*]+\*$/.test(part)
        ? { text: part.slice(1, -1), marked: true }
        : { text: part, marked: false },
    );
}

/** 空の行で段落に分ける */
export function paragraphs(text: string): string[] {
  return text
    .split(/\n{2,}/)
    .map((part) => part.trim())
    .filter((part) => part !== "");
}
