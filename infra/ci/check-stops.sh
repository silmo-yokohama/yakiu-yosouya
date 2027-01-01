#!/usr/bin/env bash
# 仕様: PRC-budget
# 設計: ARC-guards
# 止める仕掛けを、わざと超えさせて確かめる。止まらなければ失敗にする
# 使い方: infra/ci/check-stops.sh <stg|prod>
set -euo pipefail

place="$1"
here="$(dirname "$0")"

# shellcheck source=infra/ci/common.sh
source "${here}/common.sh"

# 量が0のままなら、読む所の名前が違っていて、いつまでも止まらないおそれがある
said="$("${here}/invoke.sh" "${place}" batch '{"job":"usage"}')" || { echo "${said}"; exit 1; }
echo "${said}"
if ! jq -e --arg place "${place}" '.[$place] | .DPU > 0 and .MB > 0' <<<"${said#*: }" >/dev/null; then
  echo "::error::データベースを使った量が読めていない"
  exit 1
fi

# 止める線を0まで下げる
if said="$("${here}/invoke.sh" "${place}" batch '{"job":"migrate","share":0}')"; then
  echo "::error::使った量の線を超えさせても、止まらなかった"
  exit 1
fi
echo "${said}"
grep -q OverBudgetError <<<"${said}" || { echo "::error::ほかの理由で止まった"; exit 1; }

work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT

# 動く数だけを見ると、上限が2以上でも通る。設定が1なのを先に見る
for name in batch build; do
  # 失敗の中身は公開の記録に出さず、種類だけを出す
  if ! limit="$(aws lambda get-function --function-name "$(program_name "${place}" "${name}")" \
    --query Concurrency.ReservedConcurrentExecutions --output text 2>"${work}/err")"; then
    echo "::error::${name} の設定を読めなかった $(grep -oE '\([A-Za-z]+\)' "${work}/err" | head -1 || true)"
    exit 1
  fi
  if [ "${limit}" != 1 ]; then
    echo "::error::${name} に、同時に動く数を1つにする設定が付いていない（${limit}）"
    exit 1
  fi
done

# 同じプログラムをいっぺんに呼ぶ。1回が数秒で終わるので、間を空けると重ならない
calls=5
for i in $(seq "${calls}"); do
  "${here}/invoke.sh" "${place}" build '{}' >"${work}/call-${i}" 2>&1 &
done
wait
cat "${work}"/call-*
refused="$(cat "${work}"/call-* | grep -c TooManyRequestsException || true)"
worked="$(cat "${work}"/call-* | grep -c "^$(program_name "${place}" build): " || true)"
if [ "${worked}" = 0 ] || [ $((refused + worked)) != "${calls}" ]; then
  echo "::error::ほかの理由で止まった"
  exit 1
fi
if [ "${refused}" = 0 ]; then
  echo "::error::いっぺんに呼んでも、断られなかった"
  exit 1
fi
echo "使った量と、同時に動く数の、どちらの仕掛けでも止まった（${calls}回のうち${worked}回が動いた）"
