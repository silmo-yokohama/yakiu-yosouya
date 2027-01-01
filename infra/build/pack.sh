#!/usr/bin/env bash
# 設計: ARC-services
# 入れ替えるプログラムを2つ作る。使い方: infra/build/pack.sh <置く先の空のフォルダ>
set -euo pipefail

root="$(cd "$(dirname "$0")/../.." && pwd)"
out="$(cd "$1" && pwd)"

# ---- Python（記録集め、計算、文章）----
mkdir "${out}/batch"
cp -R "${root}/batch/yakiu" "${root}/batch/migrations" "${out}/batch/"
find "${out}/batch" \( -name 'test_*.py' -o -name __pycache__ \) -prune -exec rm -r {} +
# 部品は、lock に書いてあるハッシュと合うものだけを、Lambda の機械に合わせて入れる（DEP-02）
uv export --directory "${root}/batch" --locked --no-dev --no-emit-project --quiet >"${out}/requirements.txt"
uv pip install --quiet --require-hashes --only-binary :all: --python-platform x86_64-manylinux2014 \
  --python-version "$(cat "${root}/batch/.python-version")" --target "${out}/batch" -r "${out}/requirements.txt"
(cd "${out}/batch" && zip -qr "${out}/batch.zip" .)

# ---- Astro（ページの組み立て）----
mkdir -p "${out}/build/infra/build"
cp -R "${root}/src" "${root}/public" "${root}"/{astro.config.mjs,tsconfig.json,package.json,package-lock.json,.npmrc} "${out}/build/"
cp "${root}"/infra/build/{handler,publish,upload}.mjs "${out}/build/infra/build/"
find "${out}/build/src" -name '*.test.ts' -delete
(cd "${out}/build" && npm ci --omit=dev --ignore-scripts --silent)
# 組み立てに使わない部品を外す。Lambda に置ける大きさ（広げて250MB）に収めるため
rm -rf "${out}"/build/node_modules/{@img,sharp,typescript}
find "${out}/build/node_modules" -maxdepth 3 -type d -name '*musl*' -prune -exec rm -r {} +
(cd "${out}/build" && zip -qr "${out}/build.zip" .)

limit=$((250 * 1024 * 1024))
for name in batch build; do
  size="$(du -sb "${out}/${name}" | cut -f1)"
  echo "${name}: 広げて $((size / 1024 / 1024))MB、zip で $(($(stat -c %s "${out}/${name}.zip") / 1024 / 1024))MB"
  if [ "${size}" -gt "${limit}" ]; then
    echo "::error::${name} が、Lambda に置ける大きさを超えた"
    exit 1
  fi
done
