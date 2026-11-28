#!/usr/bin/env bash
# detect_device.sh — Non-destructive read-only ADB profiler for attached Android test devices.
# Uses C:\Android\Sdk\platform-tools\adb.exe (explicitly bypassing legacy C:\adb\adb.exe).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
ADB_EXE="/c/Android/Sdk/platform-tools/adb.exe"

if [[ ! -x "${ADB_EXE}" ]]; then
  echo "ERROR: Platform-tools adb not found at ${ADB_EXE}" >&2
  exit 1
fi

if [[ "${1:-}" == "--dry-run" ]]; then
  echo "DRY-RUN: Would invoke ${ADB_EXE} devices -l and read ro.product/ro.build/meminfo/GLES properties."
  exit 0
fi

OUT_DIR="${PROJECT_ROOT}/07_DEVICE_TESTING"
SERIAL="${1:-}"

echo "=== Connected ADB Devices ==="
"${ADB_EXE}" devices -l

mapfile -t DEVICES < <("${ADB_EXE}" devices | awk 'NR>1 && $2=="device" {print $1}')
if [[ "${#DEVICES[@]}" -eq 0 ]]; then
  echo "No authorized devices attached. Enable USB debugging and authorize host key, then re-run."
  exit 0
fi

for dev in "${DEVICES[@]}"; do
  if [[ -n "${SERIAL}" && "${dev}" != "${SERIAL}" ]]; then
    continue
  fi
  safe_id="${dev//[:\/]/_}"
  out_file="${OUT_DIR}/detected_${safe_id}_profile.txt"
  {
    echo "# Read-only ADB Hardware/OS Profile for ${dev}"
    echo "timestamp=$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
    for prop in ro.product.manufacturer ro.product.model ro.product.device ro.hardware ro.board.platform \
                ro.build.version.release ro.build.version.sdk ro.build.display.id \
                ro.product.cpu.abilist ro.product.cpu.abilist64 ro.product.cpu.abilist32 \
                ro.zygote dalvik.vm.isa.arm64.variant; do
      val="$("${ADB_EXE}" -s "${dev}" shell getprop "${prop}" | tr -d '\r')"
      echo "${prop}=${val}"
    done
    echo "--- MemTotal ---"
    "${ADB_EXE}" -s "${dev}" shell grep -E "MemTotal|MemAvailable" /proc/meminfo | tr -d '\r'
    echo "--- Current WebView Provider ---"
    "${ADB_EXE}" -s "${dev}" shell dumpsys webviewupdate | head -n 25 | tr -d '\r' || true
    echo "--- SurfaceFlinger / GLES ---"
    "${ADB_EXE}" -s "${dev}" shell dumpsys SurfaceFlinger | grep -E "GLES:" | head -n 3 | tr -d '\r' || true
  } > "${out_file}"
  echo "Wrote device profile: ${out_file}"
done
