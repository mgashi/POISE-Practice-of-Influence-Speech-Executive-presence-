#!/usr/bin/env bash
# Regenerate requirements.txt (used by the Hugging Face Space and the Dockerfile) from uv.lock.
#
# CUDA runtime wheels (nvidia-*, triton, cuda-*) are left out on purpose: torch pulls the
# matching ones itself on GPU hosts, and CPU-only installs (Docker) must not download them.
set -euo pipefail
cd "$(dirname "$0")/.."
{
  echo "# Generated from uv.lock by scripts/export_requirements.sh. Do not edit by hand."
  uv export --frozen --format requirements-txt --no-dev --extra speech --no-hashes \
    --no-emit-project --no-header --no-annotate 2>/dev/null \
    | grep -vE '^(nvidia-|triton==|cuda-)'
} > requirements.txt
