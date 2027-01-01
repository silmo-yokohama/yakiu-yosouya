#!/usr/bin/env bash
# 設計: ARC-overview, ARC-guards
# AWS の構成を、1つの環境に当てるか、全部消す。記録は誰でも読めるので、住所と番号を出さない
# 使い方: infra/ci/apply.sh <stg|prod> <apply|delete>
set -euo pipefail

# shellcheck source=infra/ci/common.sh
source "$(dirname "$0")/common.sh"

place="$1"
mode="$2"
cd "$(dirname "$0")/.."
work="$(mktemp -d)"
plan="${work}/plan.tfplan"

export TF_IN_AUTOMATION=1 TF_INPUT=0 TF_VAR_place="${place}"
[ "${mode}" = delete ] && export TF_VAR_allow_delete=true

clean() { sed -uE -f ci/clean.sed; }

# 予約できるのは、アカウントの枠から100を残した分だけ
limit="$(aws lambda get-account-settings --query AccountLimit.ConcurrentExecutions --output text)"
if [ "${limit}" -lt 104 ]; then
  echo "::warning::Lambda の枠が ${limit} しかないので、同時に動く数を1つにする設定を付けない"
  export TF_VAR_run_one_at_a_time=false
fi

terraform init -no-color -reconfigure -lockfile=readonly \
  -backend-config="region=${AWS_REGION}" -backend-config="bucket=${TF_STATE_BUCKET}" \
  -backend-config="key=${place}/terraform.tfstate" | clean

# if の中で呼ぶと set -e が効かないので、1つずつ確かめて戻る
change() {
  terraform plan -no-color -out="${plan}" "$@" >"${work}/log.txt" 2>&1 || {
    errors
    return 1
  }
  terraform show -json "${plan}" >"${work}/plan.json" || return 1
  node ../scripts/check-plan.ts "${work}/plan.json" "${place}" "${mode}" || return 1
  terraform apply -no-color "${plan}" >"${work}/log.txt" 2>&1 || {
    errors
    return 1
  }
  grep 'complete' "${work}/log.txt" | clean
}

# 断られた操作の名前と理由、どの設定で起きたかだけを出す
errors() {
  grep -E 'Error:|  with ' "${work}/log.txt" | clean
  # AWS の返事は途中で折り返されるので、エラーごとに1行へつなぐ。番号の途中で切らないよう、消してから短くする
  sed 's/^Error: /\x01/' "${work}/log.txt" | tr '\n\001' ' \n' | clean |
    { grep -oE '(https response error|api error) .*' || echo "AWS の返事を取り出せなかった"; } | cut -c1-400
}

# 無料プランに入れないまま守り（WAF）が残ると、置いてあるだけで料金がかかる
remove_unpaid_plan() {
  local made
  # 控えを読めなければ、何も消さずに止まる
  made="$(terraform state list)" || return 1
  if grep -q '^aws_wafv2_web_acl\.' <<<"${made}" && ! grep -q '^aws_pricingplanmanager_subscription\.' <<<"${made}"; then
    echo "::error::無料プランに入れていない。料金のかかる守りと配信を片付ける"
    mode=delete
    change -destroy -target=aws_wafv2_web_acl.site
  fi
}

if [ "${mode}" = delete ]; then
  # 消せない守りを外してから消す。今ある物だけを直し、ない物は作らない
  made="$(terraform state list)"
  guards=()
  for name in aws_dsql_cluster.main aws_s3_bucket.main; do
    if grep -qF "${name}" <<<"${made}"; then guards+=("-target=${name}"); fi
  done
  if [ "${#guards[@]}" -gt 0 ]; then change "${guards[@]}"; fi
  change -destroy || {
    remove_unpaid_plan
    exit 1
  }
  exit 0
fi

if ! change; then
  remove_unpaid_plan
  exit 1
fi
# 全部当て終えてから印を置く。途中で失敗したときは前の印のままなので、本番の入れ替えは待つ
bucket="$(program_setting "${place}" CODE_BUCKET)"
config_mark | aws s3 cp --quiet - "$(mark_address "${bucket}")"
terraform output -no-color
