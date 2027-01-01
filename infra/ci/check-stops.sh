#!/usr/bin/env bash
# 仕様: PRC-budget
# 設計: ARC-guards
# 止める仕掛けを、わざと超えさせて確かめる。止まらなければ失敗にする
# 使い方: infra/ci/check-stops.sh <stg|prod>
set -euo pipefail

place="$1"
here="$(dirname "$0")"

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

# 同じプログラムを2つ同時に呼ぶ
first="$(mktemp)"
"${here}/invoke.sh" "${place}" build '{}' >"${first}" 2>&1 &
sleep 2
if said="$("${here}/invoke.sh" "${place}" build '{}')"; then
  echo "::error::同時に2つ動いた"
  exit 1
fi
echo "${said}"
grep -q TooManyRequestsException <<<"${said}" || { echo "::error::ほかの理由で止まった"; exit 1; }
wait $! || { cat "${first}"; exit 1; }
cat "${first}"
echo "使った量と、同時に動く数の、どちらの仕掛けでも止まった"
