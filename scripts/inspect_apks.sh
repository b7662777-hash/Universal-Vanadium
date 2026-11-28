#!/usr/bin/env bash
# inspect_apks.sh — Perform static reverse engineering on staged Vanadium APKs:
# manifests, permissions, certificates, resources, DEX (apkanalyzer + jadx), and ELF binaries.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

DRY_RUN=0
RUN_JADX=1

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=1; shift ;;
    --skip-jadx) RUN_JADX=0; shift ;;
    -h|--help) echo "Usage: $(basename "$0") [--dry-run] [--skip-jadx]"; exit 0 ;;
    *) echo "ERROR: Unknown argument: $1" >&2; exit 2 ;;
  esac
done

PYTHON_BIN="python3"
command -v python3 >/dev/null 2>&1 || PYTHON_BIN="python"

SDK_ROOT="/c/Android/Sdk"
AAPT2="${SDK_ROOT}/build-tools/35.0.0/aapt2.exe"
APKSIGNER_JAR="${SDK_ROOT}/build-tools/35.0.0/lib/apksigner.jar"
APKANALYZER="${SDK_ROOT}/cmdline-tools/latest/bin/apkanalyzer.bat"
LLVM_DIR="${SDK_ROOT}/ndk/28.2.13676358/toolchains/llvm/prebuilt/windows-x86_64/bin"
READELF="${LLVM_DIR}/llvm-readelf.exe"
STRINGS="${LLVM_DIR}/llvm-strings.exe"
CFI_VERIFY="${LLVM_DIR}/llvm-cfi-verify.exe"
JADX_JAR="${PROJECT_ROOT}/.tools/jadx/1.5.7/lib/jadx-1.5.7-all.jar"
APKTOOL_JAR="${PROJECT_ROOT}/.tools/apktool/apktool_3.0.3.jar"
SEVENZ="/c/Program Files/7-Zip/7z.exe"

to_host_path() {
  if command -v cygpath >/dev/null 2>&1; then
    cygpath -w "$1"
  else
    printf '%s\n' "$1"
  fi
}

if [[ "${DRY_RUN}" -eq 1 ]]; then
  echo "[DRY-RUN] Would analyze APKs under ${PROJECT_ROOT}/03_VANADIUM/"
  echo "[DRY-RUN] Outputs -> ${PROJECT_ROOT}/04_APK_ANALYSIS/"
  echo "[DRY-RUN] RUN_JADX=${RUN_JADX}"
  exit 0
fi

OUT="${PROJECT_ROOT}/04_APK_ANALYSIS"
LOG_FILE="${PROJECT_ROOT}/11_LOGS/inspect_apks.log"
mkdir -p "${OUT}/manifests" "${OUT}/permissions" "${OUT}/resources/apktool_out" \
  "${OUT}/dex" "${OUT}/native_libraries/extracted_so" "${OUT}/certificates" "${OUT}/package_metadata" \
  "$(dirname "${LOG_FILE}")"
: > "${LOG_FILE}"

log() {
  local msg="[$(date -u +"%Y-%m-%dT%H:%M:%SZ")] $*"
  echo "$msg" | tee -a "${LOG_FILE}"
}

APKS=(
  "browser:${PROJECT_ROOT}/03_VANADIUM/browser/TrichromeChrome.apk"
  "webview:${PROJECT_ROOT}/03_VANADIUM/webview/TrichromeWebView.apk"
  "config:${PROJECT_ROOT}/03_VANADIUM/config/VanadiumConfig.apk"
  "gos_overlay:${PROJECT_ROOT}/03_VANADIUM/config/GosOverlay.apk"
  "appstore:${PROJECT_ROOT}/03_VANADIUM/related_components/AppStore.apk"
)

run_bat() {
  local bat_win
  local java_home_win
  bat_win="$(to_host_path "$1")"
  shift
  java_home_win="$(powershell.exe -NoProfile -Command '(Get-Command java).Source | Split-Path | Split-Path' | tr -d '\r')"
  JAVA_HOME="${java_home_win}" MSYS_NO_PATHCONV=1 cmd.exe //c "${bat_win}" "$@"
}

for entry in "${APKS[@]}"; do
  tag="${entry%%:*}"
  apk="${entry#*:}"
  # Pass relative path to avoid spaces breaking apkanalyzer.bat argument splitting
  rel_apk="${apk#${PROJECT_ROOT}/}"
  wapk="$(to_host_path "${apk}")"
  base="$(basename "${apk}" .apk)"

  log "Inspecting ${base} (${tag})..."
  "${AAPT2}" dump xmltree "${wapk}" --file AndroidManifest.xml > "${OUT}/manifests/${base}_AndroidManifest.txt"
  "${AAPT2}" dump badging "${wapk}" > "${OUT}/package_metadata/${base}_badging.txt"
  "${AAPT2}" dump permissions "${wapk}" > "${OUT}/permissions/${base}_permissions.txt"
  java -jar "$(to_host_path "${APKSIGNER_JAR}")" verify --verbose --print-certs "${wapk}" > "${OUT}/certificates/${base}_certs.txt" 2>&1

  # apkanalyzer summary & DEX stats
  (cd "${PROJECT_ROOT}" && run_bat "${APKANALYZER}" apk summary "${rel_apk//\//\\}") > "${OUT}/package_metadata/${base}_summary.txt" 2>&1 || true
  if unzip -l "${apk}" | grep -q '\.dex'; then
    (cd "${PROJECT_ROOT}" && run_bat "${APKANALYZER}" dex packages "${rel_apk//\//\\}") > "${OUT}/dex/${base}_dex_packages.txt" 2>&1 || true
  fi
done

log "Running Apktool resource decoding for VanadiumConfig and GosOverlay..."
for small_apk in "${PROJECT_ROOT}/03_VANADIUM/config/VanadiumConfig.apk" "${PROJECT_ROOT}/03_VANADIUM/config/GosOverlay.apk"; do
  b="$(basename "${small_apk}" .apk)"
  java -Xmx2048m -jar "$(to_host_path "${APKTOOL_JAR}")" d -f -s -o "$(to_host_path "${OUT}/resources/apktool_out/${b}")" "$(to_host_path "${small_apk}")" >> "${LOG_FILE}" 2>&1
done

# Dump resources from browser and webview APKs
"${AAPT2}" dump resources "$(to_host_path "${PROJECT_ROOT}/03_VANADIUM/browser/TrichromeChrome.apk")" > "${OUT}/resources/TrichromeChrome_resources.txt" 2>&1 || true
"${AAPT2}" dump resources "$(to_host_path "${PROJECT_ROOT}/03_VANADIUM/webview/TrichromeWebView.apk")" > "${OUT}/resources/TrichromeWebView_resources.txt" 2>&1 || true

log "Extracting and analyzing native ELF binaries..."
SO_DIR="${OUT}/native_libraries/extracted_so"
"${SEVENZ}" e -y -o"$(to_host_path "${SO_DIR}/browser")" "$(to_host_path "${PROJECT_ROOT}/03_VANADIUM/browser/TrichromeChrome.apk")" "lib/arm64-v8a/*.so" >> "${LOG_FILE}" 2>&1
"${SEVENZ}" e -y -o"$(to_host_path "${SO_DIR}/webview")" "$(to_host_path "${PROJECT_ROOT}/03_VANADIUM/webview/TrichromeWebView.apk")" "lib/arm64-v8a/*.so" >> "${LOG_FILE}" 2>&1

ELF_REPORT="${OUT}/native_libraries/elf_inspection.txt"
: > "${ELF_REPORT}"
for so in "${SO_DIR}"/*/*.so "${PROJECT_ROOT}/03_VANADIUM/related_components"/*.so; do
  [[ -f "$so" ]] || continue
  wso="$(to_host_path "$so")"
  {
    echo "================================================================"
    echo "ELF: ${so}"
    "${READELF}" -h -d -l --notes -W "${wso}" | head -n 160
    echo "--- CFI / Security Symbol Indicators ---"
    "${READELF}" --dyn-syms -W "${wso}" 2>/dev/null | grep -E "__cfi|scudo|hardened|mallopt|__stack_chk|memtag|android_mallopt|__hwasan" | head -n 40 || true
  } >> "${ELF_REPORT}"
done

if [[ "${RUN_JADX}" -eq 1 ]]; then
  log "Decompiling browser & webview DEX via JADX (--no-res -j 8)..."
  java -Xmx4096m -cp "$(to_host_path "${JADX_JAR}")" jadx.cli.JadxCLI --no-res -j 8 -d "$(to_host_path "${OUT}/dex/jadx_out/browser")" "$(to_host_path "${PROJECT_ROOT}/03_VANADIUM/browser/TrichromeChrome.apk")" >> "${LOG_FILE}" 2>&1 || true
  java -Xmx4096m -cp "$(to_host_path "${JADX_JAR}")" jadx.cli.JadxCLI --no-res -j 8 -d "$(to_host_path "${OUT}/dex/jadx_out/webview")" "$(to_host_path "${PROJECT_ROOT}/03_VANADIUM/webview/TrichromeWebView.apk")" >> "${LOG_FILE}" 2>&1 || true
  java -Xmx2048m -cp "$(to_host_path "${JADX_JAR}")" jadx.cli.JadxCLI --no-res -j 8 -d "$(to_host_path "${OUT}/dex/jadx_out/appstore")" "$(to_host_path "${PROJECT_ROOT}/03_VANADIUM/related_components/AppStore.apk")" >> "${LOG_FILE}" 2>&1 || true
fi

log "Generating structured APK inventory JSON & Markdown..."
"${PYTHON_BIN}" "$(to_host_path "${SCRIPT_DIR}/generate_inventory.py")" \
  --project-root "$(to_host_path "${PROJECT_ROOT}")" \
  --aapt2 "$(to_host_path "${AAPT2}")" \
  --apksigner "$(to_host_path "${APKSIGNER_JAR}")"

log "APK inspection completed."
