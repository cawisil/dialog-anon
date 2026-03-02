#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Load local environment variables (e.g., HF_TOKEN, PII_FERNET_KEY) if present.
if [[ -f "$SCRIPT_DIR/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$SCRIPT_DIR/.env"
  set +a
fi

SITE_PACKAGES_DIR="$(find "$SCRIPT_DIR/.venv/lib" -maxdepth 2 -type d -name site-packages | head -n1)"

if [[ -n "${SITE_PACKAGES_DIR:-}" && -d "$SITE_PACKAGES_DIR/nvidia" ]]; then
  mapfile -t CUDA_LIB_DIRS < <(find "$SITE_PACKAGES_DIR/nvidia" -mindepth 2 -maxdepth 2 -type d -name lib | sort)
  if [[ "${#CUDA_LIB_DIRS[@]}" -gt 0 ]]; then
    LIBPATH="$(IFS=:; echo "${CUDA_LIB_DIRS[*]}")"
    export LD_LIBRARY_PATH="${LIBPATH}${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  fi
fi

exec uv run "$@"
