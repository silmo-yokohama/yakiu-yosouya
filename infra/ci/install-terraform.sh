#!/usr/bin/env bash
# 設計: ARC-guards
# Terraform の本体を、公式のコンテナから取り出す。版とダイジェストの正本は .github/terraform/Dockerfile
set -euo pipefail

image="$(sed -n 's/^FROM //p' "$(dirname "$0")/../../.github/terraform/Dockerfile")"
folder="${RUNNER_TEMP}/terraform"
mkdir -p "${folder}"
docker pull --quiet "${image}"
container="$(docker create "${image}")"
docker cp --quiet "${container}:/bin/terraform" "${folder}/terraform"
docker rm "${container}" >/dev/null
"${folder}/terraform" version
echo "${folder}" >>"${GITHUB_PATH}"
