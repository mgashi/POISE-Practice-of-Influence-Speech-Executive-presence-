#!/usr/bin/env bash
# Regenerate requirements.txt (used by the Hugging Face Space and the Dockerfile) from uv.lock.
set -euo pipefail
cd "$(dirname "$0")/.."
uv export --frozen --format requirements-txt --no-dev --no-hashes --no-emit-project \
  --no-header --output-file requirements.txt >/dev/null
sed -i '1i # Generated from uv.lock by scripts/export_requirements.sh. Do not edit by hand.' requirements.txt
