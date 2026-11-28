#!/usr/bin/env bash
# generate_hashes.sh — Compute reproducible SHA-256 hashes for extracted artifacts.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

TARGET_DIR="${1:-${PROJECT_ROOT}/03_VANADIUM}"
OUT_FILE="${2:-${PROJECT_ROOT}/01_FACTORY_METADATA/vanadium_artifacts.sha256}"

if [[ ! -d "${TARGET_DIR}" ]]; then
  echo "ERROR: Target directory does not exist: ${TARGET_DIR}" >&2
  exit 1
fi

mkdir -p "$(dirname "${OUT_FILE}")"
find "${TARGET_DIR}" -type f -print0 | sort -z | xargs -0 -r sha256sum > "${OUT_FILE}"
echo "Wrote SHA-256 manifest: ${OUT_FILE} ($(wc -l < "${OUT_FILE}") entries)"
