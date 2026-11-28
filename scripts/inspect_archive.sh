#!/usr/bin/env bash
# inspect_archive.sh — Read-only structural inventory of donor factory/install ZIP and LP metadata.
# Does not unpack images or execute any scripts inside the archive.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

DRY_RUN=0
ARCHIVE_PATH=""

usage() {
  cat <<EOF
Usage: $(basename "$0") [--dry-run] [--archive PATH]
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=1; shift ;;
    --archive) ARCHIVE_PATH="$2"; shift 2 ;;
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
  echo "ERROR: No donor install archive found." >&2
  exit 1
fi

BASENAME="$(basename "${ARCHIVE_PATH}" .zip)"
ARCHIVE_INV="${PROJECT_ROOT}/01_FACTORY_METADATA/archive_inventory/${BASENAME}_zip_contents.txt"
PART_INV="${PROJECT_ROOT}/01_FACTORY_METADATA/partition_inventory/${BASENAME}_lp_partitions.txt"
LOG_FILE="${PROJECT_ROOT}/11_LOGS/inspect_archive_${BASENAME}.log"

PYTHON_BIN="python3"
command -v python3 >/dev/null 2>&1 || PYTHON_BIN="python"

to_py_path() {
  if command -v cygpath >/dev/null 2>&1 && "${PYTHON_BIN}" -c "import sys; raise SystemExit(0 if sys.platform=='win32' else 1)" 2>/dev/null; then
    cygpath -w "$1"
  else
    printf '%s\n' "$1"
  fi
}

if [[ "${DRY_RUN}" -eq 1 ]]; then
  echo "[DRY-RUN] Would inspect archive: ${ARCHIVE_PATH}"
  echo "[DRY-RUN] Output archive inventory: ${ARCHIVE_INV}"
  echo "[DRY-RUN] Output LP partition table: ${PART_INV}"
  exit 0
fi

mkdir -p "$(dirname "${ARCHIVE_INV}")" "$(dirname "${PART_INV}")" "$(dirname "${LOG_FILE}")"

{
  echo "=== FILE TYPE ==="
  file "${ARCHIVE_PATH}" || true
  echo ""
  echo "=== ZIP INVENTORY (unzip -l) ==="
  unzip -l "${ARCHIVE_PATH}"
} > "${ARCHIVE_INV}"

"${PYTHON_BIN}" "$(to_py_path "${SCRIPT_DIR}/extraction/extract_super_partitions.py")" \
  --archive "$(to_py_path "${ARCHIVE_PATH}")" \
  --inspect-only > "${PART_INV}"

echo "[$(date -u +"%Y-%m-%dT%H:%M:%SZ")] Inspected ${ARCHIVE_PATH} -> ${ARCHIVE_INV}, ${PART_INV}" | tee -a "${LOG_FILE}"
