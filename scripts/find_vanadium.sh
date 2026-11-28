#!/usr/bin/env bash
# find_vanadium.sh — Selectively extract Vanadium browser, WebView, config, and
# platform configuration files from extracted partition images and stage copies under 03_VANADIUM/.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

DRY_RUN=0
PART_DIR="${PROJECT_ROOT}/02_EXTRACTED/partitions"
LOG_FILE="${PROJECT_ROOT}/11_LOGS/find_vanadium.log"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=1; shift ;;
    --part-dir) PART_DIR="$2"; shift 2 ;;
    -h|--help) echo "Usage: $(basename "$0") [--dry-run] [--part-dir DIR]"; exit 0 ;;
    *) echo "ERROR: Unknown argument: $1" >&2; exit 2 ;;
  esac
done

SEVENZ_BIN="7z"
if [[ -x "/c/Program Files/7-Zip/7z.exe" ]]; then
  SEVENZ_BIN="/c/Program Files/7-Zip/7z.exe"
elif ! command -v 7z >/dev/null 2>&1; then
  echo "ERROR: 7z not found." >&2
  exit 1
fi

to_host_path() {
  if command -v cygpath >/dev/null 2>&1 && [[ "${SEVENZ_BIN}" == *.exe ]]; then
    cygpath -w "$1"
  else
    printf '%s\n' "$1"
  fi
}

PRODUCT_IMG="${PART_DIR}/product_a.img"
SYSTEM_IMG="${PART_DIR}/system_a.img"
SYSTEM_EXT_IMG="${PART_DIR}/system_ext_a.img"

for img in "${PRODUCT_IMG}" "${SYSTEM_IMG}" "${SYSTEM_EXT_IMG}"; do
  if [[ ! -f "$img" ]]; then
    echo "ERROR: Required partition image missing: $img" >&2
    exit 1
  fi
done

if [[ "${DRY_RUN}" -eq 1 ]]; then
  echo "[DRY-RUN] Would extract Vanadium & config subsets from:"
  echo "  ${PRODUCT_IMG}"
  echo "  ${SYSTEM_IMG}"
  echo "  ${SYSTEM_EXT_IMG}"
  echo "[DRY-RUN] Would stage Vanadium components under ${PROJECT_ROOT}/03_VANADIUM/"
  exit 0
fi

mkdir -p "$(dirname "${LOG_FILE}")" \
  "${PROJECT_ROOT}/02_EXTRACTED/product" \
  "${PROJECT_ROOT}/02_EXTRACTED/system" \
  "${PROJECT_ROOT}/02_EXTRACTED/system_ext" \
  "${PROJECT_ROOT}/03_VANADIUM/browser/oat/arm64" \
  "${PROJECT_ROOT}/03_VANADIUM/webview/oat/arm64" \
  "${PROJECT_ROOT}/03_VANADIUM/config" \
  "${PROJECT_ROOT}/03_VANADIUM/related_components"

log() {
  local msg="[$(date -u +"%Y-%m-%dT%H:%M:%SZ")] $*"
  echo "$msg" | tee -a "${LOG_FILE}"
}

: > "${LOG_FILE}"

run_7z_extract() {
  local dest="$1"
  local img="$2"
  shift 2
  local rc=0
  "${SEVENZ_BIN}" x -y -o"$(to_host_path "${dest}")" "$(to_host_path "${img}")" "$@" >> "${LOG_FILE}" 2>&1 || rc=$?
  # 7-Zip returns exit code 1 for non-fatal warnings (such as AVB hash-tree tail data after ext4).
  if [[ "${rc}" -gt 1 ]]; then
    echo "ERROR: 7z extraction failed with code ${rc} for ${img}. See ${LOG_FILE}." >&2
    return "${rc}"
  fi
}

log "Extracting selective trees from product_a.img..."
run_7z_extract "${PROJECT_ROOT}/02_EXTRACTED/product" "${PRODUCT_IMG}" \
  "app/TrichromeChrome/*" \
  "app/TrichromeWebView/*" \
  "app/VanadiumConfig/*" \
  "overlay/GosOverlay.apk" \
  "priv-app/AppStore/*" \
  "etc/*"

log "Extracting selective trees from system_a.img..."
run_7z_extract "${PROJECT_ROOT}/02_EXTRACTED/system" "${SYSTEM_IMG}" \
  "system/build.prop" \
  "system/etc/permissions/*" \
  "system/etc/sysconfig/*" \
  "system/etc/default-permissions/*" \
  "system/etc/selinux/*" \
  "system/etc/public.libraries.txt" \
  "system/framework/framework-res.apk" \
  "system/lib64/libchrome.so" \
  "system/lib64/libwebviewchromium_loader.so" \
  "system/lib64/libwebviewchromium_plat_support.so"

log "Extracting selective trees from system_ext_a.img..."
run_7z_extract "${PROJECT_ROOT}/02_EXTRACTED/system_ext" "${SYSTEM_EXT_IMG}" \
  "etc/*"

log "Staging Vanadium artifacts into 03_VANADIUM/..."
cp -f "${PROJECT_ROOT}/02_EXTRACTED/product/app/TrichromeChrome/TrichromeChrome.apk" \
  "${PROJECT_ROOT}/03_VANADIUM/browser/"
cp -f "${PROJECT_ROOT}/02_EXTRACTED/product/app/TrichromeChrome/oat/arm64/"* \
  "${PROJECT_ROOT}/03_VANADIUM/browser/oat/arm64/"

cp -f "${PROJECT_ROOT}/02_EXTRACTED/product/app/TrichromeWebView/TrichromeWebView.apk" \
  "${PROJECT_ROOT}/03_VANADIUM/webview/"
cp -f "${PROJECT_ROOT}/02_EXTRACTED/product/app/TrichromeWebView/oat/arm64/"* \
  "${PROJECT_ROOT}/03_VANADIUM/webview/oat/arm64/"

cp -f "${PROJECT_ROOT}/02_EXTRACTED/product/app/VanadiumConfig/VanadiumConfig.apk" \
  "${PROJECT_ROOT}/03_VANADIUM/config/"
cp -f "${PROJECT_ROOT}/02_EXTRACTED/product/overlay/GosOverlay.apk" \
  "${PROJECT_ROOT}/03_VANADIUM/config/"
cp -f "${PROJECT_ROOT}/02_EXTRACTED/system/system/etc/permissions/android.software.webview.xml" \
  "${PROJECT_ROOT}/03_VANADIUM/config/"

cp -f "${PROJECT_ROOT}/02_EXTRACTED/product/priv-app/AppStore/AppStore.apk" \
  "${PROJECT_ROOT}/03_VANADIUM/related_components/"
cp -f "${PROJECT_ROOT}/02_EXTRACTED/system/system/framework/framework-res.apk" \
  "${PROJECT_ROOT}/03_VANADIUM/related_components/"
cp -f "${PROJECT_ROOT}/02_EXTRACTED/system/system/lib64/libchrome.so" \
  "${PROJECT_ROOT}/02_EXTRACTED/system/system/lib64/libwebviewchromium_loader.so" \
  "${PROJECT_ROOT}/02_EXTRACTED/system/system/lib64/libwebviewchromium_plat_support.so" \
  "${PROJECT_ROOT}/03_VANADIUM/related_components/"

log "Selective extraction and 03_VANADIUM staging completed."
