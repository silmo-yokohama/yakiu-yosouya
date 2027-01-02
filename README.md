# やきう予想屋

プロ野球の全試合を、判断材料と理屈つきで毎朝予想し、その日のうちに答え合わせをするサイト。2027年の開幕の前の公開に向けて作っている。

## できること

- 朝11時に、その日の全試合の予想と理由を読む
- 夕方から夜に、結果、採点、言い訳を読む
- 両リーグの順位表と一言コメント、貯金の折れ線を見る
- 開幕の前に、両リーグの順位予想を読む

どれも、まだ作っている途中。進み具合は [issue](https://github.com/silmo-yokohama/yakiu-yosouya/issues) で見られる。

## 動かし方

Node.js 24 と [uv](https://docs.astral.sh/uv/) 0.14 が要る。

1. `npm ci --ignore-scripts`
2. `npm run dev`
3. `http://localhost:4321` を開く

今は架空の見本で動く。ほかの場面は `SITE_SCENE=night npm run dev` のように選ぶ。場面の名前は [見本の一覧](src/data/sample/index.ts) にある。

## 検査

`npm run check`

## 作り方と判断の理由

記録集めと計算は Python、画面は Astro で作り、AWS のサーバーなしの構成で1日4回動かす。試合の数字はプログラムが出し、AI は文章だけを書く。NPB や球団の公式サイトではない。

- [なぜこの構成か](docs/decisions/app/0001-aws-serverless.md)
- [なぜこの4つの材料で点数を付けるか](docs/decisions/app/0002-four-factors.md)

## 文書

- 何を作っているか: [docs/specs/overview.md](docs/specs/overview.md)
- どう作っているか: [docs/design/architecture.md](docs/design/architecture.md)
- 文書の一覧: [docs/README.md](docs/README.md)
