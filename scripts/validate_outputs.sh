#!/usr/bin/env bash
# validate_outputs.sh — Verify donor archive integrity, expected directory layout,
# checksums, and required generated reports/scripts.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

ERRORS=0

check_file() {
  local f="${PROJECT_ROOT}/$1"
  if [[ ! -s "$f" ]]; then
    echo "MISSING_OR_EMPTY: $1"
    ERRORS=$((ERRORS + 1))
  else
    echo "OK: $1 ($(wc -c < "$f" | tr -d '[:space:]') bytes)"
  fi
}

echo "=== CHECKING DONOR SIGNATURE & HASHES ==="
"${SCRIPT_DIR}/verify_donor.sh" >/dev/null && echo "OK: donor signature still valid" || { echo "FAIL: donor signature"; ERRORS=$((ERRORS + 1)); }

if [[ -f "${PROJECT_ROOT}/01_FACTORY_METADATA/vanadium_artifacts.sha256" ]]; then
  (cd "${PROJECT_ROOT}" && sha256sum -c "01_FACTORY_METADATA/vanadium_artifacts.sha256")
else
  echo "MISSING: 01_FACTORY_METADATA/vanadium_artifacts.sha256"
  ERRORS=$((ERRORS + 1))
fi

echo "=== CHECKING CORE SCRIPTS ==="
for s in verify_donor.sh inspect_archive.sh extract_relevant_partitions.sh find_vanadium.sh inspect_apks.sh generate_inventory.py generate_hashes.sh validate_outputs.sh testing/detect_device.sh extraction/extract_super_partitions.py; do
  check_file "09_SCRIPTS/$s"
done

echo "=== CHECKING STAGED VANADIUM ARTIFACTS ==="
check_file "03_VANADIUM/browser/TrichromeChrome.apk"
check_file "03_VANADIUM/webview/TrichromeWebView.apk"
check_file "03_VANADIUM/config/VanadiumConfig.apk"
check_file "03_VANADIUM/config/GosOverlay.apk"

echo "=== CHECKING APK ANALYSIS OUTPUTS ==="
check_file "04_APK_ANALYSIS/package_metadata/apk_inventory.json"
check_file "04_APK_ANALYSIS/dex/TrichromeChrome_dex_packages.txt"
check_file "04_APK_ANALYSIS/dex/TrichromeWebView_dex_packages.txt"
check_file "04_APK_ANALYSIS/dex/AppStore_dex_packages.txt"
check_file "04_APK_ANALYSIS/native_libraries/elf_inspection.txt"

echo "=== CHECKING DEPENDENCY AUDITS & DEVICE PLANS ==="
for d in android_framework grapheneos chromium native security_features; do
  check_file "05_DEPENDENCY_AUDIT/$d/audit.md"
done
for t in realme1 galaxy_tab_a7 emulator; do
  check_file "07_DEVICE_TESTING/$t/device_plan.md"
done

echo "=== CHECKING STAGE 0-13 & STRATEGY REPORTS ==="
for r in environment_report.md tool_inventory.md extraction_report.md apk_inventory.md apk_reverse_engineering.md apk_analysis.md architecture.md grapheneos_dependency_audit.md chromium_patch_analysis.md security_gap_analysis.md dependency_report.md security_report.md portability_assessment.md compatibility_matrix.md build_feasibility.md implementation_plan.md signing_and_distribution.md testing_report.md phase_b_webview_plan.md project_status.md strategy_a_original_apk.md strategy_b_apk_repackaging.md strategy_c_dex_smali.md strategy_d_native_reuse.md strategy_e_partial_source_build.md strategy_f_hybrid_application_port.md strategy_g_full_source_build.md strategy_h_hybrid_config.md strategy_i_downstream_fork.md strategy_j_alternatives.md all_strategy_comparison.md min_sdk_29_validation.md android17_compatibility.md security_preservation_matrix.md package_identity_audit.md webview_strategy.md final_recommendation.md; do
  check_file "08_REPORTS/$r"
done

if [[ "${ERRORS}" -gt 0 ]]; then
  echo "VALIDATION FAILED: ${ERRORS} issue(s) found." >&2
  exit 1
fi
echo "VALIDATION PASSED."
