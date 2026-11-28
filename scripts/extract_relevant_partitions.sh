#!/usr/bin/env bash
# extract_relevant_partitions.sh — Non-destructively extract system_a, system_ext_a, and product_a
# from the verified GrapheneOS install ZIP without flashing or altering the donor archive.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

DRY_RUN=0
ARCHIVE_PATH=""
PARTITIONS="system_a,system_ext_a,product_a"
OUT_DIR="${PROJECT_ROOT}/02_EXTRACTED/partitions"

usage() {
  cat <<EOF
Usage: $(basename "$0") [--dry-run] [--archive PATH] [--partitions list] [--out-dir DIR]
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=1; shift ;;
    --archive) ARCHIVE_PATH="$2"; shift 2 ;;
    --partitions) PARTITIONS="$2"; shift 2 ;;
    --out-dir) OUT_DIR="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "ERROR: Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "${ARCHIVE_PATH}" ]]; then
  for cand in "${PROJECT_ROOT}"/00_INPUT/original/*-install-*.zip "${PROJECT_ROOT}"/*-install-*.zip; do
    if [[ -f "$cand" ]]; then
      ARCHIVE_PATH="$cand"
      break
    fi
  done
fi

if [[ -z "${ARCHIVE_PATH}" || ! -f "${ARCHIVE_PATH}" ]]; then
  echo "ERROR: No donor archive found." >&2
  exit 1
fi

PYTHON_BIN="python3"
command -v python3 >/dev/null 2>&1 || PYTHON_BIN="python"

to_py_path() {
  if command -v cygpath >/dev/null 2>&1 && "${PYTHON_BIN}" -c "import sys; raise SystemExit(0 if sys.platform=='win32' else 1)" 2>/dev/null; then
    cygpath -w "$1"
  else
    printf '%s\n' "$1"
  fi
}

LOG_FILE="${PROJECT_ROOT}/11_LOGS/extract_partitions.log"
mkdir -p "$(dirname "${LOG_FILE}")"

EXTRA_ARGS=()
[[ "${DRY_RUN}" -eq 1 ]] && EXTRA_ARGS+=(--dry-run)

echo "[$(date -u +"%Y-%m-%dT%H:%M:%SZ")] Starting selective extraction (${PARTITIONS}) from ${ARCHIVE_PATH}" | tee -a "${LOG_FILE}"
"${PYTHON_BIN}" "$(to_py_path "${SCRIPT_DIR}/extraction/extract_super_partitions.py")" \
  --archive "$(to_py_path "${ARCHIVE_PATH}")" \
  --partitions "${PARTITIONS}" \
  --out-dir "$(to_py_path "${OUT_DIR}")" \
  "${EXTRA_ARGS[@]}" 2>&1 | tee -a "${LOG_FILE}"

if [[ "${DRY_RUN}" -eq 0 ]]; then
  echo "[$(date -u +"%Y-%m-%dT%H:%M:%SZ")] Generating partition SHA-256 checksums" | tee -a "${LOG_FILE}"
  sha256sum "${OUT_DIR}"/*.img | tee "${PROJECT_ROOT}/01_FACTORY_METADATA/partition_inventory/extracted_partitions.sha256"
fi
