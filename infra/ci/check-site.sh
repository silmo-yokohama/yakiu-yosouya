#!/usr/bin/env bash
# 仕様: PRC-budget
# 設計: ARC-guards
# サイトの入口を確かめる。構成を変える役割で動かす
# 使い方: infra/ci/check-site.sh <stg|prod>
set -euo pipefail

place="$1"
# shellcheck source=infra/ci/common.sh
source "$(dirname "$0")/common.sh"
setting() {
  aws ssm get-parameter --with-decryption --name "$(parameter_name "${place}" "$1")" --query Parameter.Value --output text
}
url="$(setting site-url)"
password="$(setting site-password)"
echo "::add-mask::${url}"
echo "::add-mask::$(cut -d/ -f3 <<<"${url}")"
echo "::add-mask::${password}"

expect() {
  local name="$1" wanted="$2" got="$3"
  if [[ ! "${got}" =~ ^(${wanted})$ ]]; then
    echo "::error::${name}: ${got}（${wanted} のはず）"
    exit 1
  fi
  echo "${name}: ${got}"
}
# 作ったばかりの住所は、引けるまで少しかかる
status() { curl --retry 5 --retry-all-errors -s -o /dev/null -w '%{http_code}' --max-time 30 "$@"; }
# 合言葉は、動いているコマンドの一覧に出ないよう、標準入力で渡す
status_with() { status -K - "${url}" <<<"user = \"fan:$1\""; }

expect "合言葉なし" 401 "$(status "${url}")"
expect "違う合言葉" 401 "$(status_with wrong)"
# 変えたばかりの合言葉は、世界中の入口に行き渡るまで少しかかる。3分まで待つ
for _ in {1..18}; do
  answer="$(status_with "${password}")" || true
  [ "${answer}" = 401 ] || break
  sleep 10
done
# まだ何も置いていない環境は404になる
expect "正しい合言葉" "200|404" "${answer}"

bucket="$(program_setting "${place}" SITE_BUCKET)"
expect "S3 を直接" 403 "$(status "https://${bucket}.s3.${AWS_REGION}.amazonaws.com/index.html")"
for name in batch build; do
  urls="$(aws lambda list-function-url-configs --function-name "$(program_name "${place}" "${name}")" --query 'length(FunctionUrlConfigs)' --output text)"
  expect "${name} を外から呼べる住所の数" 0 "${urls}"
done
