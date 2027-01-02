# 決定記録

なぜそう決めたかを、1つの決定につき1つのファイルで残す。書く基準、置き方、書き方は、共通の [決定記録](https://github.com/silmo-yokohama/dev-guideline/blob/v1/rules/docs.md#doc-10) にある。

共通の決まりの決定は [dev-guideline](https://github.com/silmo-yokohama/dev-guideline/blob/main/docs/decisions/README.md) に、AI レビューの決定は [ai-review](https://github.com/silmo-yokohama/ai-review/blob/main/docs/decisions/README.md) に書く。ここには、このリポジトリだけの決定だけを書く。

## 一覧

今どうなっているかは「今の形」の文書を読む。決定記録は、なぜそうなったかを追うときに読む。

### app

| 番号                                      | 題                                                     | 状態                         | 今の形                                                                                          |
| ----------------------------------------- | ------------------------------------------------------ | ---------------------------- | ----------------------------------------------------------------------------------------------- |
| [0001](app/0001-aws-serverless.md)        | AWS のサーバーなしの構成で動かす                       | 決定                         | [全体のつながり](../design/architecture.md#arc-overview-全体のつながり)                         |
| [0002](app/0002-four-factors.md)          | 点数に入れる材料を4つにし、重みを50%にする             | 決定                         | [得点の見込み](../specs/flows/estimate.md)                                                      |
| [0003](app/0003-preseason-factors.md)     | 順位予想に入れる観点と、寄せる割合を決める             | 決定                         | [順位予想](../specs/flows/preseason.md)                                                         |
| [0004](app/0004-split-ai-usage.md)        | サイトの文はクレジット、裏の調べは普段の枠で書く       | 決定                         | [朝の調べ物と反省](../specs/flows/notes.md)、[使った量で止める](../specs/flows/budget.md)       |
| [0005](app/0005-npb-data.md)              | NPB公式の数字を、試合の数字と名前だけ使う              | 一部変更（0016、0017、0018） | [判断材料と取得元](../specs/flows/materials.md)、[取得元の数字を止める](../specs/flows/stop.md) |
| [0008](app/0008-one-page-per-game.md)     | 1試合を1ページから読み、日付と対戦と回戦で番号を付ける | 決定                         | [データの作り](../design/data.md)                                                               |
| [0009](app/0009-page-addresses.md)        | 試合のページの住所を、試合の番号で組む                 | 決定                         | [ページの作り方](../design/architecture.md#arc-pages-ページの作り方)                            |
| [0010](app/0010-vue-for-interactions.md)  | 動きのある部品だけを Vue で作る                        | 決定                         | [ページの作り方](../design/architecture.md#arc-pages-ページの作り方)                            |
| [0011](app/0011-data-as-json.md)          | 組み立てに渡すデータを、JSON で S3 に置く              | 決定                         | [ページの作り方](../design/architecture.md#arc-pages-ページの作り方)                            |
| [0012](app/0012-preseason-half.md)        | 順位予想の出入りと年齢は、半分のままにする             | 決定                         | [順位予想](../specs/flows/preseason.md)                                                         |
| [0015](app/0015-staging-reads-copies.md)  | 検証環境には、本番が残したページの写しを読ませる       | 決定                         | [守りの作り](../design/architecture.md#arc-guards-守りの作り)                                   |
| [0016](app/0016-sportsnavi-supplement.md) | スポーツナビの1球ごとの記録を、文章の話題にだけ補う    | 決定                         | [1球ごとの記録](../specs/flows/materials.md#prc-pitches-1球ごとの記録)                          |
| [0017](app/0017-drop-nulldata.md)         | ヌルデータ置き場を使わない                             | 決定                         | [判断材料と取得元](../specs/flows/materials.md#prc-materials-判断材料と取得元)                  |
| [0018](app/0018-player-careers.md)        | 選手の賞、ドラフト、いた球団も、文章の話に使う         | 決定                         | [判断材料と取得元](../specs/flows/materials.md#prc-materials-判断材料と取得元)                  |
| [0019](app/0019-story-numbers.md)         | 報道で調べた因縁の数も、予想の文に載せる               | 決定                         | [朝の調べ物の JSON の形](../design/architecture.md#arc-notes-朝の調べ物の-json-の形)            |

### development

| 番号                                                   | 題                                                                 | 状態             | 今の形                                                                                                               |
| ------------------------------------------------------ | ------------------------------------------------------------------ | ---------------- | -------------------------------------------------------------------------------------------------------------------- |
| [0006](development/0006-staging-and-roles.md)          | 検証環境を持ち、Actions に貸す役割を3つに分ける                    | 一部変更（0013） | [守りの作り](../design/architecture.md#arc-guards-守りの作り)                                                        |
| [0007](development/0007-python-and-astro.md)           | Python と Astro を1つのリポジトリに置き、検査を1つにまとめる       | 決定             | [層の分け方](../design/architecture.md#arc-layers-層の分け方)、[自動の検査](../development/quality.md#自動の検査)    |
| [0013](development/0013-fewer-approvals.md)            | AWS の承認は、全部消すときと、新しいサービスを始めるときだけにする | 決定             | [守りの作り](../design/architecture.md#arc-guards-守りの作り)、[構成を変える](../operations/runbook.md#構成を変える) |
| [0014](development/0014-one-approval-before-launch.md) | 公開の前の OK は、計画の1回と公開の前の1回にまとめる               | 決定             | [公開までの OK](../roadmap.md#公開までの-ok)                                                                         |
