#!/usr/bin/env bash
# 仕様: SCR-fans
# 設計: ARC-pages, ARC-guards
# キャラクターの絵を、サイトの置き場の pictures/ に置く。絵は公開リポジトリに入れられないので、手で動かすときに入力で渡す。
# 入力は { "face-smile": "webp を base64 にした字", ... } の JSON。1回に渡せるのは、GitHub の決まりで全部で65,535字まで。
# 中身を公開の記録に出さないよう、環境変数に入れず、GitHub が置いたファイルから読む
# 使い方: infra/ci/put-pictures.sh <stg|prod>
set -euo pipefail

# shellcheck source=infra/ci/common.sh
source "$(dirname "$0")/common.sh"
place="$1"
# 置いてよい名前。src/domain/pictures.ts の PLACED と同じ（put-pictures.test.ts が見る）
ALLOWED="face-fire face-smile face-doubt face-blank face-pale face-cry face-closed face-angry \
cap-t cap-g cap-db cap-c cap-s cap-d cap-h cap-f cap-b cap-e cap-l cap-m hood seer flames"
work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT

stop() {
  echo "::error::$1"
  exit 1
}

jq -r '.inputs.pictures // ""' "${GITHUB_EVENT_PATH}" >"${work}/input.json"
# 2つ並んだ JSON は、あとのほうしか確かめられずに通ってしまうので、1つだけかも見る
jq -se 'length == 1 and (.[0] | type == "object" and length > 0 and all(.[]; type == "string"))' "${work}/input.json" >/dev/null 2>&1 ||
  stop "絵の入力が、名前と中身の組になっていない"
# 組み立てが書き出す絵（.svg）や、ほかの置き場を指す名前を受け取らない
jq -e --arg allowed "${ALLOWED}" 'keys - ($allowed | split(" ")) == []' "${work}/input.json" >/dev/null ||
  stop "決めていない名前の絵がある"

# 全部を確かめてから置く。途中で止まると、前の絵と混ざるため
mapfile -t names < <(jq -r 'keys[]' "${work}/input.json")
for name in "${names[@]}"; do
  file="${work}/${name}.webp"
  jq -r --arg name "${name}" '.[$name]' "${work}/input.json" | base64 -d >"${file}" 2>/dev/null ||
    stop "${name} を読めない"
  [ "$(head -c 4 "${file}")$(tail -c +9 "${file}" | head -c 4)" = RIFFWEBP ] || stop "${name} が webp ではない"
done

bucket="$(program_setting "${place}" build SITE_BUCKET 2>"${work}/err")" ||
  stop "置く先を読めなかった $(error_kind "${work}/err")"
for name in "${names[@]}"; do
  # 手元に残してよい長さは、組み立てが置く絵（infra/build/upload.mjs の headersOf）と同じ
  aws s3 cp --quiet "${work}/${name}.webp" "s3://${bucket}/pictures/${name}.webp" \
    --content-type image/webp --cache-control "public, max-age=60" 2>"${work}/err" ||
    stop "${name} を置けなかった $(error_kind "${work}/err")"
done
echo "置いた絵: ${#names[@]}枚"
