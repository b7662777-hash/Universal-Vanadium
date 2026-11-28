#!/usr/bin/env bash
# verify_donor.sh — Verify GrapheneOS factory/install archive SSH signature & SHA-256.
# Non-destructive: reads input files only and writes verification logs under 00_INPUT/ and 11_LOGS/.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

DRY_RUN=0
ARCHIVE_PATH=""
SIG_PATH=""
ALLOWED_SIGNERS=""

usage() {
  cat <<EOF
Usage: $(basename "$0") [--dry-run] [--archive PATH] [--sig PATH] [--allowed-signers PATH]

Defaults search 00_INPUT/original/ and project root for *-install-*.zip.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=1; shift ;;
    --archive) ARCHIVE_PATH="$2"; shift 2 ;;
    --sig) SIG_PATH="$2"; shift 2 ;;
    --allowed-signers) ALLOWED_SIGNERS="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "ERROR: Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

# Auto-detect donor archive if not specified
if [[ -z "${ARCHIVE_PATH}" ]]; then
  for cand in "${PROJECT_ROOT}"/00_INPUT/original/*-install-*.zip "${PROJECT_ROOT}"/*-install-*.zip; do
    if [[ -f "$cand" ]]; then
      ARCHIVE_PATH="$cand"
      break
    fi
  done
fi

if [[ -z "${ARCHIVE_PATH}" || ! -f "${ARCHIVE_PATH}" ]]; then
  echo "ERROR: No donor install archive (*-install-*.zip) found." >&2
  exit 1
fi

[[ -z "${SIG_PATH}" ]] && SIG_PATH="${ARCHIVE_PATH}.sig"
if [[ -z "${ALLOWED_SIGNERS}" ]]; then
  if [[ -f "${PROJECT_ROOT}/00_INPUT/signatures/allowed_signers" ]]; then
    ALLOWED_SIGNERS="${PROJECT_ROOT}/00_INPUT/signatures/allowed_signers"
  else
    ALLOWED_SIGNERS="${PROJECT_ROOT}/allowed_signers"
  fi
fi

for req in "${ARCHIVE_PATH}" "${SIG_PATH}" "${ALLOWED_SIGNERS}"; do
  if [[ ! -f "$req" ]]; then
    echo "ERROR: Required file not found: $req" >&2
    exit 1
  fi
done

BASENAME="$(basename "${ARCHIVE_PATH}" .zip)"
LOG_FILE="${PROJECT_ROOT}/11_LOGS/verify_donor_${BASENAME}.log"
SHA_OUT="${PROJECT_ROOT}/00_INPUT/checksums/${BASENAME}.sha256"
SIG_OUT="${PROJECT_ROOT}/00_INPUT/signatures/${BASENAME}_verification.txt"

log() {
  local msg="[$(date -u +"%Y-%m-%dT%H:%M:%SZ")] $*"
  echo "$msg"
  if [[ "${DRY_RUN}" -eq 0 ]]; then
    echo "$msg" >> "${LOG_FILE}"
  fi
}

if [[ "${DRY_RUN}" -eq 1 ]]; then
  echo "[DRY-RUN] Would verify archive: ${ARCHIVE_PATH}"
  echo "[DRY-RUN] Signature file:       ${SIG_PATH}"
  echo "[DRY-RUN] Allowed signers:      ${ALLOWED_SIGNERS}"
  echo "[DRY-RUN] Output SHA-256:       ${SHA_OUT}"
  echo "[DRY-RUN] Output verification:  ${SIG_OUT}"
  exit 0
fi

mkdir -p "$(dirname "${LOG_FILE}")" "$(dirname "${SHA_OUT}")" "$(dirname "${SIG_OUT}")"
: > "${LOG_FILE}"

log "Verifying donor archive: ${ARCHIVE_PATH}"
log "Signature file: ${SIG_PATH}"
log "Allowed signers: ${ALLOWED_SIGNERS}"

# Compute SHA-256 and size
FILE_SIZE="$(wc -c < "${ARCHIVE_PATH}" | tr -d '[:space:]')"
SHA_LINE="$(sha256sum "${ARCHIVE_PATH}")"
echo "${SHA_LINE}" > "${SHA_OUT}"
log "File size (bytes): ${FILE_SIZE}"
log "SHA-256: ${SHA_LINE}"

# Verify SSH ed25519 signature (GrapheneOS factory images namespace)
VERIFY_OUT="$(ssh-keygen -Y verify -f "${ALLOWED_SIGNERS}" -I contact@grapheneos.org -n "factory images" -s "${SIG_PATH}" < "${ARCHIVE_PATH}" 2>&1)" || {
  log "ERROR: Signature verification FAILED!"
  log "${VERIFY_OUT}"
  exit 1
}

{
  echo "Timestamp: $(date -u +"%Y-%m-%dT%H:%M:%SZ")"
  echo "Archive: ${ARCHIVE_PATH}"
  echo "SizeBytes: ${FILE_SIZE}"
  echo "SHA256: ${SHA_LINE%% *}"
  echo "Signature: ${SIG_PATH}"
  echo "AllowedSigners: ${ALLOWED_SIGNERS}"
  echo "VerificationOutput: ${VERIFY_OUT}"
} > "${SIG_OUT}"

log "Signature verification SUCCEEDED: ${VERIFY_OUT}"
