#!/usr/bin/env bash
# 設計: ARC-services, ARC-guards
# プログラムを1回動かし、終わるまで待つ。失敗の中身は公開の記録に出さず、種類だけを出す
# 使い方: infra/ci/invoke.sh <stg|prod> <batch|build> <渡す JSON>。WAIT_SECONDS は待つ秒数で、なければ終わるまで
set -euo pipefail

# shellcheck source=infra/ci/common.sh
source "$(dirname "$0")/common.sh"
name="$(program_name "$1" "$2")"
work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT
answer="${work}/answer.json"
# 長い仕事を待つ間に、途中の機器に切られないようにする
printf '[default]\ntcp_keepalive = true\n' >"${work}/config"
export AWS_CONFIG_FILE="${work}/config"
# Linux の初めの設定では、確かめの合図が2時間出ない。その前に切られると、終わっても返事が届かない
[ -z "${GITHUB_ACTIONS:-}" ] || sudo sysctl -qw net.ipv4.tcp_keepalive_time=60
# やり直すと、同じ仕事が2回動く
export AWS_MAX_ATTEMPTS=1
if ! failed="$(aws lambda invoke --function-name "${name}" --cli-binary-format raw-in-base64-out --payload "$3" \
  --cli-read-timeout "${WAIT_SECONDS:-0}" --query FunctionError --output text "${answer}" 2>"${answer}.err")"; then
  # 例: TooManyRequestsException（もう1つが動いている）、ResourceNotFoundException（まだない）
  kind="$(error_kind "${answer}.err")"
  # 待ち切れたときは、AWS の返事がないので種類が空になる
  grep -q "Read timeout" "${answer}.err" && kind="(ReadTimeout)"
  echo "${name} を呼べなかった ${kind}"
  exit 1
fi
if [ "${failed}" != None ]; then
  echo "${name} が止まった（$(jq -r '.errorType // "理由なし"' "${answer}")）"
  exit 1
fi
echo "${name}: $(cat "${answer}")"
