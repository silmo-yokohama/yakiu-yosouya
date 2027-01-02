#!/usr/bin/env bash
# 仕様: PRC-replay
# 設計: ARC-services
# 昨季の1日分の試合を、短い回に分けて AI に書かせ、ページに足す。1回で頼むと、長く待つうちに返事を受け取れないことがある
# 使い方: infra/ci/preview.sh <stg|prod> <日。空なら、記録のそろった最後の日> <true なら、前に途中で止まった分の続きから>
set -euo pipefail

here="$(dirname "$0")"
[[ "$2" =~ ^([0-9]{4}-[0-9]{2}-[0-9]{2})?$ ]] || { echo "日の形が違う"; exit 1; }
[[ "$3" =~ ^(true|false)$ ]] || { echo "続きかどうかの形が違う"; exit 1; }
# 空のまま続きを頼むと、前の回と違う日を選ぶことがある
[ "$3" = false ] || [ -n "$2" ] || { echo "続きから書くときは、日を入れる"; exit 1; }
day="$2" more="$3"
# 返事を失ったときに、いつまでも待たない。プログラムが打ち切られる1800秒（infra/programs.tf の timeout）より長くし、
# 動いているうちにこのジョブが終わって、入れ替えと重なることがないようにする
export WAIT_SECONDS=1860
# 新しい回を始めてよい秒数。最後の回の待ちと、ページの組み立て（infra/programs.tf の build の timeout）を足しても、
# ジョブの上限（jobs.yml の timeout-minutes）に収まる長さ。この関係は preview.test.ts が確かめる
last_start="${LAST_START_SECONDS:-1200}"
while ((SECONDS < last_start)); do
  told="$("${here}/invoke.sh" "$1" batch "{\"job\":\"preview\",\"day\":\"${day}\",\"more\":${more}}")" || { echo "${told}"; exit 1; }
  echo "${told}"
  # 途中までの分も、失敗したときに見られるようにする
  "${here}/invoke.sh" "$1" build '{}'
  left="$(jq -er '."残り"' <<<"${told#*: }")"
  day="$(jq -er '."試した日"' <<<"${told#*: }")"
  [ "${left}" -gt 0 ] || exit 0
  more=true
done
echo "書き残しがある"
exit 1
