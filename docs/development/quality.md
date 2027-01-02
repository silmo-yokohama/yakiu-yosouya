# 品質の決まり（yakiu-yosouya）

このリポジトリだけの品質の決まり。共通の部分は [品質の決まり](https://github.com/silmo-yokohama/dev-guideline/blob/v1/rules/quality.md) に従う。

## 自動の検査

| 検査           | コマンド                                            | 確かめること                                                                                                                  |
| -------------- | --------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| フォーマット   | `npm run format:check`                              | Astro の側と文書の書式。直すのは `npm run format`                                                                             |
| Lint           | `npm run lint`                                      | TypeScript と Astro の書き方。`any` と、HTML の差し込みを止める。`.vue` は見ない                                              |
| 型             | `npm run typecheck`                                 | Astro の側の型。`.vue` は見ない。設定は [tsconfig.json](../../tsconfig.json)                                                  |
| 単体テスト     | `npm run test`                                      | Astro の側の決まりと、層の向き。`.vue` の HTML の差し込みもここで止める。公開リポジトリに入れないものが混ざっていないかも見る |
| Python の側    | `npm run check:batch`                               | 書式と Lint（Ruff）、型（mypy）、単体テスト（pytest）、部品の版の一覧が古くないか、層の向き                                   |
| 文書のつながり | `npm run check:docs`                                | リンク、ID、`仕様:` と `設計:` の行                                                                                           |
| 組み立て       | `npm run build`                                     | ページを組み立てられるか                                                                                                      |
| AWS の設定     | `terraform fmt`、`validate`、`test`（CI だけ）      | 書式と書き方、環境の取り違え、止める設定。AWS にはつながない                                                                  |
| PR の題と版    | （CI だけ）                                         | 題の形（[版とリリースノート](workflow.md#版とリリースノート)）                                                                |
| 秘密の鍵       | （CI だけ）                                         | 鍵やトークンの混入                                                                                                            |
| 危ない書き方   | GitHub の CodeQL（既定の設定）と、Ruff の `S`       | 共通の QA-15                                                                                                                  |
| 入れないもの   | `npm run check:public -- --range origin/main..HEAD` | 途中のコミットにも、公開リポジトリに入れないものが混ざっていないか                                                            |
| 文章           | `npx --no-install lint-text --base origin/main`     | 変えた文書の読みやすさ                                                                                                        |

手元では `npm run check` で回せる。回す順番は [package.json](../../package.json) の `check` が正本。「CI だけ」のもの、危ない書き方、入れないもの、文章は含まない。push の前に、入れないものと文章の行も回す。

公開リポジトリに入れないものの検査（[public-files.ts](../../scripts/public-files.ts)）は、コミットの前に変えたファイルを見る。CI では、PR の題、本文、全部のコミットと、最後の形を見る。main に入ったコミットの文も見る。見るのは、ファイルの名前とよくある形だけ。NPB公式の数字を書き写した文書までは見分けられないので、書く人が [守る約束](../specs/overview.md#ovw-promises-守る約束) を確かめる。

CodeQL は、既定の設定で有効にしてある。見る言語は、GitHub が main の中身から決める。PR に CodeQL の結果が付かないときは、GitHub の設定の画面で言語を確かめる。

## コミットの前の検査

`.githooks/pre-commit` が、変えたファイルの書式と Lint、入れないものの混入、文書のつながり、文章を見る。`.githooks/pre-push` は、main へ直接 push するのを止める。有効にする手順は [AGENTS.md](../../AGENTS.md#作業の始めに) にある。

## テスト

- 置き場所と名前は共通の [QA-12](https://github.com/silmo-yokohama/dev-guideline/blob/v1/rules/quality.md#qa-12)、期待値の決め方は [QA-13](https://github.com/silmo-yokohama/dev-guideline/blob/v1/rules/quality.md#qa-13) に従う
- 1つの対象に決まらない検査は、Astro の側は `tests/`、Python の側は `batch/tests/` に置く
- 取得元のページの見本は、架空の球団と選手を使って自分で書く。本物のページを写さない。見本の HTML、JSON、YAML には「架空の見本」と書く。設定の JSON と YAML には要らない。どれを設定と見るかの一覧と、設定を足すときの置き場所は、[public-files.ts](../../scripts/public-files.ts) の `CONFIG_FILES` が正本
- テストから、取得元のページ、AI、AWS を呼ばない。返ってくる形をまねたデータを渡す
- 時刻と乱数は引数で渡し、いつ動かしても答えが変わらないようにする

## 作業する AI の権限

本番と、秘密に触れる操作を、[settings.json](../../.claude/settings.json) で止める。ゆるめる変更は、SilMo さんの OK が要る（共通の APV-05）。

| 止めているもの                                                                                 | 理由                                                                                          |
| ---------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| 鍵、環境変数、AWS の設定の値と控えのファイルを読むこと                                         | 値が会話や記録に残るため                                                                      |
| `aws` のコマンドと、`terraform` の当てる、消す、控えを変える操作                               | AWS を変える道を、GitHub の Actions だけにするため                                            |
| GitHub の環境の承認を押すこと、環境の設定を変えること                                          | [承認](../design/architecture.md#arc-guards-守りの作り) は、SilMo さんが押すため              |
| Actions の実行を流し直すこと                                                                   | 古い Infra の実行を流し直すと、承認なしで古い構成が当たるため。動かし直すときは、新しく動かす |
| GitHub の公開の範囲、既定のブランチ、main の守りを変えること。検査の合格の印を自分で付けること | 守りを自分で外せないようにするため                                                            |
| 公開した版、タグ、issue を消すこと。CI の鍵と変数、外への通知を触ること                        | 戻せないか、外へ漏れるため                                                                    |
| main へ直接 push すること                                                                      | 検査とレビューを通らないものを入れないため。止めるのは pre-push                               |

- コマンドの形で止めるのは、よくある打ち方だけ。別の打ち方までは防げない。確実に守るのは、AWS の役割の権限と借りられる場所（設計書の ARC-guards）
- settings.json が効くのは、このリポジトリを開いた Claude Code だけ。`.githooks` は、[作業の始めに](../../AGENTS.md#作業の始めに) の手順を済ませた所でだけ効く

## 止めている検査の決まり

なし。コメントを書ける形式で止めているものは、止めた場所に理由を書いてある。

## 書き方

- Python は、関数の引数と返り値に型を書く。`Any` と `type: ignore` を使わない。使うときは理由を書く
- Astro の側は、`.astro` と `.vue` の中に計算を書かず、`src/domain/` の関数を呼ぶ
- 数字の決まり（重み、上限、日数）は、名前を付けた定数にし、仕様書の ID を添える
