# 変更の進め方（yakiu-yosouya）

このリポジトリだけの進め方。ブランチ、コミット、PR、マージの流れは、共通の [変更の進め方](https://github.com/silmo-yokohama/dev-guideline/blob/v1/rules/workflow.md) に従う。ここには、技術で違うところと、このリポジトリだけの決まりを書く。

## 変更の入口

| 変えるもの                                  | 入口                                                                                                                                          | 確かめ方                           |
| ------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------- |
| [作る順番](../roadmap.md#作る順番) のタスク | 前提条件のそろった issue を選び、PR を出す。計画の OK は済んでいるので、始める前に聞かない                                                    | 自動の検査と AI のレビュー         |
| ほかの変更                                  | プランニングするかを聞いてから（共通の [ROLE-10](https://github.com/silmo-yokohama/dev-guideline/blob/v1/rules/roles.md#role-10)）、PR を出す | 自動の検査と AI のレビュー         |
| 毎日の予想と結果                            | 決まった時刻の更新が、データベースとページを書き換える。PR は通らない                                                                         | 検算と、別の AI の確かめ           |
| 離脱の理由、試合の因縁、KPT                 | 毎朝、予定タスクの AI が調べ、`morning-notes` ブランチに書く。main には触らない（[朝の調べ物と反省](../specs/flows/notes.md)）                | 朝の更新が、形と出典を確かめて読む |

PR にラベルは付けなくてよい。下書きでない PR は、全部 AI レビューが動く。

## ブランチとデプロイ

どの変更を main へ直接出し、どれを release にためるかは、共通の [FLOW-14](https://github.com/silmo-yokohama/dev-guideline/blob/v1/rules/workflow.md#flow-14) に従う。

- main に入ったものは本番へ、`release/*` に入ったものは検証環境へ出す。入れ替えるのは [deploy.yml](../../.github/workflows/deploy.yml)
- 小さい直しでも心配なものは、`release/*` のブランチに入れ、AI が検証環境で動かして確かめてから main へ出す。検証環境へ入れ替えられるのは `release/*` だけのため
- 検証環境は1つで、最後に push した release の中身になる。そのため、release は同時に1本だけにし、前の release が main に入ってから次を切る。開いている release があれば、心配な小さい直しもそこへ入れる
- AWS の構成は、main に入ると検証環境に当たり、確かめが通ったら、続けて本番に当たる。承認を待つのは [守りの作り](../design/architecture.md#arc-guards-守りの作り) の「承認」に当たるときだけ。当てるのは [infra.yml](../../.github/workflows/infra.yml)、手順は [手順書](../operations/runbook.md)

## OK が要る変更の当てはめ

共通の [OK が要る変更](https://github.com/silmo-yokohama/dev-guideline/blob/v1/rules/approval.md#ok-required) が、このリポジトリでどれに当たるか。読み方は共通の [各リポジトリが書くこと](https://github.com/silmo-yokohama/dev-guideline/blob/v1/rules/approval.md#apv-13) のとおり（足すものだけで、ゆるめられない）。

ファイルの場所や部品の版で決まるものは、[担当と OK の一覧](../../.github/ai-review-rules.yml) が正本。AI レビューはこの一覧で判定する。ここには、それで決まらないものだけを書く。

- **ファイルの場所で決まらない当てはめ:**
  - APV-01: AI への頼み方を変えて、文の型か口調が変わる変更。点数に入れる材料と重みを変える変更
  - APV-02: AWS の構成で、置いたデータを消す変更（残す日数を短くするものを含む）
  - APV-03: AI のモデルを替えて、月の見込みの額が上がる変更。取得元を足す変更。AWS の構成で、月の見込みの額が上がるか、新しいサービスを使い始める変更
  - APV-05: AWS の構成で、プログラムの権限、外から見える範囲、止める仕掛けの線をゆるめる変更。手順書で、SilMo さんがすると決めたことを AI に移す変更。NPB公式の数字を取りに行く回数か、取る項目を増やす変更
- **このリポジトリだけで足す項目:** なし

サイトの公開までは、上に当たる変更のうち [公開までの OK](../roadmap.md#公開までの-ok) に書いたものを、計画の OK で入れる。PR の「SilMo さんの OK」には、当たる ID のあとに「計画の OK で兼ねる」と書き、OK の日と、当てはまる行の文を写す（共通の [APV-10](https://github.com/silmo-yokohama/dev-guideline/blob/v1/rules/approval.md#apv-10)）。行の範囲に収まるか迷ったら、入れずに待つ。

AWS の構成と手順書の直しのうち、上に当たらないものは、OK を待たない。入れて当たったあとに、変わったことを一言で伝える。

毎日の AI の文は、1本ずつ見せずに公開してよいと決まっている（2026-12-31 の計画の OK）。

## 版とリリースノート

FLOW-16 を始めた。main が変わるたびに、[release.yml](../../.github/workflows/release.yml) が版を1つ上げ、タグとリリースノートを出す。どこを上げるかは PR の題で決まる。決め方と、うまくいかないときは、共通の [版とリリースノートを自動で出す部品](https://github.com/silmo-yokohama/dev-guideline/blob/v1/release/README.md) にある。

- **番号の正本:** Git のタグ。`package.json` に `version` は書かない。`batch/pyproject.toml` の `version` は、道具が求めるので置いてあるだけで使わない
- **PR の題:** `種類: 変えたこと` の形にする。そのままリリースノートになるので、あとで読んで分かる文にする。形が違うと [version.yml](../../.github/workflows/version.yml) の検査で落ちる
- **更新履歴:** 版ごとの更新履歴の画面はない

## 使い終わったブランチ

PR をマージすると、[branches.yml](../../.github/workflows/branches.yml) がそのブランチを消す。消すものと戻し方は、共通の [使い終わったブランチを消す部品](https://github.com/silmo-yokohama/dev-guideline/blob/v1/branches/README.md) にある。

- **残すブランチ:** `morning-notes`。朝の調べ物を毎日書き足すため。branches.yml の `keep` に書いてある

## データベースの変更

データの形を足す、変える、消す変更は、OK が要る（APV-02）。形の意味は [データの作り](../design/data.md) にある。

1. `batch/migrations/` に、次の番号のファイルを足す。当て終えたファイルは直さない。直しても、もう一度は当たらないため
2. 1つのファイルに、形を変える文を1つだけ書く。Aurora DSQL は、形を変える文を1回のまとまりに1つしか受け付けず、データの書き込みとも混ぜられない
3. 文は `IF NOT EXISTS`、消すときは `IF EXISTS` の形で書く。当てた直後に止まっても、もう一度当てられるようにするため
4. 項目を足すときは、空を許す形で足す。前からある行には、あとから値を入れる
5. 項目を消す、名前を変えるときは、使うコードをなくす PR を先に出す。消すのは、そのあとの別の PR で行う。途中で戻せるようにするため。消す文が Aurora DSQL で通るかは、公式の説明で先に確かめる
6. 同じ PR で、[データの作り](../design/data.md) と、読み書きするコードとテストを直す

当てるプログラムは [migrate.py](../../batch/yakiu/store/migrate.py)。まだ当てていないものだけを、番号の順に当てる。手元のテストは、同じファイルを使って、メモリの中のデータベース（SQLite）で動かす。検証環境と本番へは、入れ替えのたびに deploy.yml が当てる。

## 部品の更新

- 更新は Dependabot が週に1回 PR を出す。設定は [dependabot.yml](../../.github/dependabot.yml)。npm、Python、CI で使う uv の本体、Terraform の本体と部品、GitHub Actions の部品を見る。出てから7日たった版だけにする
- Dependabot が自分で push し直した PR は、AI レビューが動かない（共通の [FLOW-12](https://github.com/silmo-yokohama/dev-guideline/blob/v1/rules/workflow.md#flow-12)）。このリポジトリはラベルを使わないので、マージの前に PR を下書きに変え、すぐに下書きを外してレビューを動かす。それまでは、判定の印のワークフローが動いていれば印が「待ち」になり、main へ入れられない
- dev-guideline と、その `peerDependencies` にある部品（`textlint` と2つの preset）は、手の PR で一緒に上げる（共通の [DEP-01](https://github.com/silmo-yokohama/dev-guideline/blob/v1/rules/supply-chain.md#dep-01)）。部品の版は `peerDependencies` に合わせる
- 版とリリースノートの部品と、ブランチを消す部品も、dev-guideline の中にある。npm の部品と同じ PR で、4か所を同じ SHA にする。そろっているかはテストが見る
- 鍵の混入を見る gitleaks は、Dependabot が版を上げない。手の PR で、[ci.yml](../../.github/workflows/ci.yml) の版と SHA-256 を一緒に直す（DEP-01、[APV-04](https://github.com/silmo-yokohama/dev-guideline/blob/v1/rules/approval.md#apv-04)）。値は公式のリリースの `checksums.txt` を見る
- Terraform の本体は、公式のコンテナから取り出す。版は [Dockerfile](../../.github/terraform/Dockerfile) に書き、Dependabot が上げる。AWS を扱う部品と `infra/.terraform.lock.hcl` も Dependabot が上げる
- npm の部品を手で足すときは、`npm install --before={7日前の日付}` で入れる。Python の側は、`batch/pyproject.toml` の `exclude-newer` が同じことをする

### 大きい版上げを止めている部品

| 部品          | 止めている版 | 止めている理由                                                            | 戻す条件                             |
| ------------- | ------------ | ------------------------------------------------------------------------- | ------------------------------------ |
| `typescript`  | 7 から       | `@astrojs/check` と `typescript-eslint` が、TypeScript 7 に対応していない | どちらも TypeScript 7 に対応したとき |
| `@types/node` | 25 から      | 動かす Node.js（[.nvmrc](../../.nvmrc)）が 24 のため                      | `.nvmrc` の版を上げるとき            |
