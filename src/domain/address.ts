// 設計: ARC-pages
// ページの住所。公開したあとは変えない（docs/decisions/app/0009）

export const ADDRESS = {
  top: "/",
  about: "/about/",
  terms: "/terms/",
  game: (id: string) => `/games/${id}/`,
  /** 過去の答え合わせで行を開いたときに読む、試合前の理由の JSON */
  reasons: (id: string) => `/games/${id}/reasons.json`,
  results: (year: number) => `/results/${year}/`,
  preseason: (year: number) => `/preseason/${year}/`,
  picture: (name: string) => `/pictures/${name}.svg`,
} as const;
