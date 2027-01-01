#!/usr/bin/env bash
# 設計: ARC-guards
# GitHub の身分証で AWS の役割を1時間だけ借り、あとのステップへ渡す。外の Action は使わない（DEP-02）
# 使い方: ROLE=<役割の住所> infra/ci/login.sh
set -euo pipefail

export AWS_REGION=ap-northeast-1

if [ -z "${ROLE:-}" ]; then
  echo "::error::役割の住所が、GitHub の秘密の値に入っていない"
  exit 1
fi
token="$(curl -sSf -H "Authorization: bearer ${ACTIONS_ID_TOKEN_REQUEST_TOKEN}" \
  "${ACTIONS_ID_TOKEN_REQUEST_URL}&audience=sts.amazonaws.com" | jq -r .value)"
echo "::add-mask::${token}"
# 役割の住所の中の、アカウント番号
account="$(cut -d: -f5 <<<"${ROLE}")"
echo "::add-mask::${account}"

if ! answer="$(aws sts assume-role-with-web-identity --duration-seconds 3600 \
  --role-arn "${ROLE}" --role-session-name "run-${GITHUB_RUN_ID}" --web-identity-token "${token}" 2>/dev/null)"; then
  echo "::error::AWS の役割を借りられなかった。借りられるブランチと、環境の承認を見る"
  exit 1
fi
read -r id secret session < <(jq -r '.Credentials | [.AccessKeyId, .SecretAccessKey, .SessionToken] | @tsv' <<<"${answer}")
for value in "${id}" "${secret}" "${session}"; do echo "::add-mask::${value}"; done
{
  echo "AWS_ACCESS_KEY_ID=${id}"
  echo "AWS_SECRET_ACCESS_KEY=${secret}"
  echo "AWS_SESSION_TOKEN=${session}"
  echo "AWS_REGION=${AWS_REGION}"
} >>"${GITHUB_ENV}"
echo "AWS の役割を借りた"
