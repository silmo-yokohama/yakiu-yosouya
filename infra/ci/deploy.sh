#!/usr/bin/env bash
# 設計: ARC-services
# プログラムを入れ替え、データの形を当て、ページを組み立てる
# 使い方: infra/ci/deploy.sh <stg|prod> <batch.zip と build.zip のあるフォルダ>
set -euo pipefail

place="$1"
folder="$2"
here="$(dirname "$0")"

# shellcheck source=infra/ci/common.sh
source "${here}/common.sh"

# 本番では、今の設定が当たるまで待つ。当たる前に入れ替えると、まだない設定をプログラムが読みに行く。
# 当て終えた infra.yml が、もう一度ここを呼ぶ。検証環境は、release の設定を当てる道がないので見ない
applied_mark() {
  local bucket
  bucket="$(program_setting prod build CODE_BUCKET)" && aws s3 cp --only-show-errors "$(mark_address "${bucket}")" -
}
if [ "${place}" = prod ]; then
  if ! applied="$(applied_mark 2>&1)"; then
    # まだ何も作っていないか、一度も当て終えていない
    grep -qE 'ResourceNotFoundException|NoSuchKey|\(404\)' <<<"${applied}" || { echo "::error::本番の構成の印を読めなかった"; exit 1; }
    applied=まだない
  fi
  if [ "${applied}" != "$(config_mark)" ]; then
    echo "::warning::AWS の構成がまだ当たっていないので、入れ替えない。Infra が当て終えると入れ替わる"
    exit 0
  fi
fi

bucket="$(program_setting "${place}" build CODE_BUCKET)"
for name in batch build; do
  key="$(program_key "${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}" "${name}")"
  function="$(program_name "${place}" "${name}")"
  aws s3 cp --quiet "${folder}/${name}.zip" "s3://${bucket}/${key}"
  aws lambda update-function-code --function-name "${function}" --s3-bucket "${bucket}" --s3-key "${key}" >/dev/null
  aws lambda wait function-updated-v2 --function-name "${function}"
  echo "${name} を入れ替えた"
done

# 使った量で止まっていても、ページの直しと、前の版への戻しはできるようにする。組み立てはデータベースを使わない
stopped=0
said="$("${here}/invoke.sh" "${place}" batch '{"job":"migrate"}')" || stopped=1
echo "${said}"
if [ "${stopped}" = 1 ] && ! grep -q OverBudgetError <<<"${said}"; then exit 1; fi
"${here}/invoke.sh" "${place}" build '{}'
if [ "${stopped}" = 1 ]; then
  echo "::error::使った量で止まっているので、データの形は当てていない。ページは入れ替えた"
  exit 1
fi
