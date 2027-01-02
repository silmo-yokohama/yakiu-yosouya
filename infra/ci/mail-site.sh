#!/usr/bin/env bash
# 設計: ARC-services, ARC-guards
# 合言葉が変わってから1時間のうちに当てた回だけ、住所と合言葉を SilMo さんへメールで送る。AWS に入れない出先のスマホからも開けるように
# 公開の記録には、送ったかどうかだけを出す。構成を変える役割で動かす
# 使い方: infra/ci/mail-site.sh <stg|prod>
set -euo pipefail

place="$1"
# shellcheck source=infra/ci/common.sh
source "$(dirname "$0")/common.sh"
# 入口の確かめで止まっても当て直せば送れるよう、変わった回だけに絞らない
recent_seconds=3600

work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT
# 失敗の文には住所が入ることがあるので、種類だけを出す
ask() {
  if ! aws "$@" 2>"${work}/error"; then
    echo "::error::住所と合言葉のメールを送れない $(error_kind "${work}/error")" >&2
    exit 1
  fi
}

ask ssm get-parameter --with-decryption --name "$(parameter_name "${place}" site-password)" --output json >"${work}/password.json"
changed="$(date -d "$(jq -r .Parameter.LastModifiedDate "${work}/password.json")" +%s)"
if (($(date +%s) - changed > recent_seconds)); then
  echo "合言葉はこの1時間に変わっていないので、メールは送らない"
  exit 0
fi
ask ssm get-parameter --name "$(parameter_name "${place}" site-url)" --output json >"${work}/url.json"
password="$(jq -r .Parameter.Value "${work}/password.json")"
url="$(jq -r .Parameter.Value "${work}/url.json")"
echo "::add-mask::${password}"
echo "::add-mask::${url}"
echo "::add-mask::$(cut -d/ -f3 <<<"${url}")"

topic="$(ask lambda get-function-configuration --function-name "$(program_name "${place}" batch)" --query Environment.Variables.ALERT_TOPIC --output text)"
ready="$(ask sns get-topic-attributes --topic-arn "${topic}" --query Attributes.SubscriptionsConfirmed --output text)"
if [ "${ready}" = 0 ]; then
  echo "::error::メールの宛先が、まだ確かめられていない"
  exit 1
fi

case "${place}" in
  stg) title="検証環境" ;;
  *) title="本番" ;;
esac
# 合言葉が、動いているコマンドの一覧に出ないよう、ファイルで渡す
cat >"${work}/mail.txt" <<MAIL
やきう予想屋（${title}）のページの開き方

これを押すと開く:
${url/https:\/\//https://fan:${password}@}

聞かれたとき、開かないとき:
住所: ${url}
ユーザー名: fan
パスワード: ${password}
MAIL
ask sns publish --topic-arn "${topic}" --subject "yakiu-${place} site" --message "file://${work}/mail.txt" --output json >/dev/null
echo "住所と合言葉をメールで送った"
