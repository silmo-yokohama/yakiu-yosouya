# shellcheck shell=bash
# 設計: ARC-overview, ARC-guards
# ほかのスクリプトが読み込む。環境ごとの名前の決まり（正本は infra/main.tf と programs.tf）を、シェルではここだけに書く

# 呼ぶ側が場所を移っても使えるよう、読み込んだときに決めておく
repository="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

# 公開の記録に出してよい形に直す
clean() { sed -uE -f "${repository}/infra/ci/clean.sed"; }

# Terraform の記録から、断られた理由を取り出す。番号の途中で切らないよう、消してから取り出す
reasons() { clean | awk -f "${repository}/infra/ci/errors.awk"; }

# AWS の返事から、公開の記録に出してよい失敗の種類だけを取り出す。例: (AccessDeniedException)。使い方: error_kind <ファイル>
error_kind() { grep -oE '\([A-Za-z]+\)' "$1" | head -1 || true; }

# 使い方: program_name <stg|prod> <batch|build>
program_name() { echo "yakiu-$1-$2"; }

# 使い方: parameter_name <stg|prod> <名前>
parameter_name() { echo "/yakiu/$1/$2"; }

# 使い方: program_setting <stg|prod> <batch|build> <環境変数の名前>。プログラムに渡してある設定を読む
program_setting() {
  aws lambda get-function-configuration --function-name "$(program_name "$1" "$2")" \
    --query "Environment.Variables.$3" --output text
}

# サイトを開くときのユーザー名。入口（infra/edge/viewer-request.js）は合言葉だけを見るので、何でもよい
# shellcheck disable=SC2034
site_user=fan

# 住所と合言葉を、公開の記録で伏せる。使い方: mask_site <住所> <合言葉>
mask_site() { printf '::add-mask::%s\n' "$1" "$(cut -d/ -f3 <<<"$1")" "$2"; }

# 入れ替えるプログラムを渡す所。頭は、7日で消す範囲（infra/storage.tf の prefix）と同じにする（infra/ci/ci.test.ts が見る）
# 使い方: program_key <実行の番号> <batch|build>
program_key() { echo "programs/$1/$2.zip"; }

# 当て終えた構成の印を置く所。7日で消す範囲の外に置く。使い方: mark_address <バケットの名前>
mark_address() { echo "s3://$1/config-mark"; }

# AWS の構成の印。同じ設定なら同じ値になる。infra.yml の paths と、同じ一覧にする（infra/ci/ci.test.ts が見る）
config_mark() {
  (
    cd "${repository}"
    sha256sum infra/*.tf infra/.terraform.lock.hcl infra/edge/viewer-request.js .nvmrc batch/.python-version |
      sha256sum | cut -d' ' -f1
  )
}
