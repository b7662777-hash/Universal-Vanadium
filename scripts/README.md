# Scripts

All scripts are copied **byte-identically** from the development workspace, so the
repository records exactly the code that produced the released binaries. They
contain absolute paths from that workspace (`ROOT = Path(r"r:\Vanadium Port")`) and
several read staged files that are not published here. This is deliberate: making
them portable would mean editing them, which would break the correspondence with
the build evidence.

Read the module docstring at the top of each file before running it. Several open
files for writing; none deletes or moves anything, but you should still check.

## Build

| Script | Purpose | Inputs | Outputs | Modifies files | Tested |
|---|---|---|---|---|---|
| `build_universal_m158_repaired.py` | The released pipeline: applies patches 01–05 and repairs R1–R17, regenerates the whole tree, builds, aligns, signs and self-checks | decoded upstream tree under `03_VANADIUM/official_m158/working/` | `10_BUILDS/universal_m158/debugging/repaired_browser*.apk`, patch files | Yes — regenerates the working tree and writes patches | Yes, produced the released artifacts |
| `build_universal_m158_dexsafe.py` | Earlier DEX-safe build (the five-patch experimental set); imported by the repaired pipeline for shared steps | same | experimental APKs under `experiments/` | Yes | Yes |
| `build_universal_m158_exp.py` | First experimental build (pre-DEX-safe); kept for history | same | `experiments/*.apk` | Yes | Yes, superseded |
| `rebuild_config_only.py` | Rebuild only the config APKs after a versionCode fix | config tree | `UniversalVanadiumConfig-227/228` APKs | Yes | Yes |
| `regen_manifest.py` | Regenerate the experiment manifest and `SHA256SUMS` after a config rebuild | built APKs | `experiment_build_manifest.json`, `SHA256SUMS.txt` | Yes | Yes |

## Repair (patch generators / rewriters)

Each module applies one repair (or generates one helper class) to the decoded
tree. They are called by the build pipeline; they can also be run standalone
against a tree that is already decoded.

| Script | Repair | Purpose | Modifies files |
|---|---|---|---|
| `repair/bulk_api_guard.py` | R6 | Rewrites every call to an API 32/33/34 method to a generated `uv.repair.ApiGuard.mNN` helper; derives thresholds from `android.jar`. Produced 200 helpers / 399 call sites / 148 files | Yes, whole tree |
| `repair/resource_api_compat.py` | R7 | Splits Material 3 dynamic colour tokens and styles across `values/`, `values-v31/`, `values-v34/` | Yes, `res/` |
| `repair/overlay_transform_compat.py` | R8 | Isolates the API-32 buffer-transform-hint listener behind proxy classes | Yes |
| `repair/back_invoked_compat.py` | R9 | Guards `OnBackAnimationCallback` registration at API 34 | Yes |
| `repair/contrast_change_compat.py` | R10 | Isolates `UiModeManager$ContrastChangeListener` (API 34) | Yes |
| `repair/locale_manager_compat.py` | R11 | Routes `LocaleManager` (API 33) calls through a compat class with `LocaleList` fallbacks | Yes |
| `repair/stream_compat.py` | R12 | Replaces `InputStream.readAllBytes()` (API 33) in the config ruleset parser | Yes |
| `repair/accessibility_action_compat.py` | R13 | Inline-guards API 30–34 `AccessibilityAction` static fields in `w2.<clinit>` | Yes |
| `repair/handwriting_gesture_compat.py` | R14 | Isolates API-34 stylus handwriting classes in `onCreateInputConnection` | Yes |
| `repair/back_callback_compat.py` | R15 | Isolates `OnBackInvokedCallback` (API 33) in the menu/popup back handler | Yes |
| `repair/duration_scale_compat.py` | R16 | Isolates `ValueAnimator$DurationScaleChangeListener` (API 33) | Yes |
| `repair/ui_insets_api30_compat.py` | R17 | Restores API-30 guards inside `oih.smali` | Yes |
| `repair/assemble_from_tree.py` | — | Fast path: re-pack, align and sign an already-patched tree without regenerating it. `--arch {arm64,x86_64}` | Yes, output APK only |

## Analysis / validation

| Script | Purpose | Inputs | Tested |
|---|---|---|---|
| `analysis/check_apiguard.py` | Build gate: re-derives each generated helper's required register width from its target descriptor and fails on mismatch. **Run this before installing any build** | path to `ApiGuard.smali` | Yes, current output is `ApiGuard.smali: OK` |
| `analysis/dex_api_method_scan.py` | Lists every `android.*` method the APK calls that is absent from a given `android.jar` — the scan that found the 235 references | `<apk> <android.jar>` | Yes |
| `analysis/dex_api_class_scan.py` | Class-level companion: lists referenced `android.*` classes absent from a jar (constructor/class-load hazards) | `<apk> <android.jar>` | Yes |
| `analysis/verify_build.py` | Independent post-build verification of the required checks, re-derived from artifacts rather than trusting the build script | built APK paths | Yes |
| `analysis/verify_substitutions.py` | Confirms the string-only config substitutions landed in the patched tree | tree | Yes |
| `analysis/dex_method_analysis.py` | Determines whether moving a method definition reduces `classes.dex` method_ids (answer: no) | decoded tree | Yes, analytical |
| `analysis/dex_relocation_analysis.py` | Proves no class can be relocated without leaving inbound references | decoded tree | Yes, analytical |
| `analysis/dex_relocation_candidates.py` | Ranks clases by relocation safety (result: no perfect candidate) | decoded tree | Yes |
| `analysis/dex_relocation_net.py` | Computes the exact net `method_ids` delta per relocation | decoded tree | Yes |
| `analysis/dex_leaf_classes.py` | Finds relocatable leaf classes | decoded tree | Yes |
| `analysis/dex_budget_analysis.py` | Budget impact of each candidate patch design; no CLI arguments | decoded tree | Yes |
| `analysis/dex_design_eval.py` | Simulates candidate designs against the method-ID limit | decoded tree (temp copy) | Yes |

## Testing

| Script | Purpose | Arguments | Tested |
|---|---|---|---|
| `testing/test_api31_launch.py` | Boots `uv_api31` if needed, installs browser + config, launches, polls 40 s, writes logcat/crash/exit files | `--serial --tag --browser --config --no-install --wait --keep-running` | Yes, used for every API-31 round |
| `testing/test_m158_runtime_matrix.py` | API-34 scenarios A–D (browser alone, matching config, wrong-signer config, config upgrade) plus clean verify | `--serial --browser --cfg227 --cfg228 --cfgbad --case --trace-out` | Yes |
| `testing/test_m158_avd.py` | Earlier single-scenario AVD harness with full logcat capture | see header | Yes |
| `testing/detect_device.sh` | Read-only ADB profiler: lists attached devices, API level, ABIs | none | Yes |

## Provenance / inventory (analysis phase)

| Script | Purpose | Notes |
|---|---|---|
| `acquire_gitlab_m158.py` | Resolves the pinned commit and downloads the official prebuilts from GitLab, recording URLs and hashes | Network access; writes the staged APKs and `pinned_commit_downloads.json` |
| `verify_official_vanadium_repo.py` | Cross-checks staged APKs against the upstream repository and `SHA256SUMS` | Read-only |
| `verify_donor.sh` | Verifies the donor factory image's checksums and signature | Read-only; needs the donor ZIP present |
| `analyze_m158_internals.py` | Static analysis of the upstream APKs: DEX counts, ELF inspection, manifest and resource summary | Read-only |
| `generate_inventory.py` | Structured JSON/Markdown inventory of the staged APKs (`--help` for arguments) | Writes inventory files |
| `generate_hashes.sh` | Recomputes SHA-256 for staged artifacts | Writes `SHA256SUMS.txt` |
| `inspect_apks.sh` | Manifest, permission, certificate, resource, DEX and ELF inspection of the staged APKs | Needs apktool, jadx, apkanalyzer on `PATH` |
| `inspect_archive.sh` | Read-only structural inventory of the donor ZIP and LP metadata | Does not unpack |
| `extract_relevant_partitions.sh` | Extracts `system_a`, `system_ext_a`, `product_a` from the donor ZIP without flashing | Writes extracted images |
| `extraction/extract_super_partitions.py` | Inspects sparse/LP super partitions and extracts selected logical partitions | Writes images |
| `find_vanadium.sh` | Selects and stages the Vanadium APKs and platform config from extracted partitions | Writes into `03_VANADIUM/` |
| `validate_outputs.sh` | Checks donor integrity, expected directory layout, checksums and required reports | Read-only |

## Conventions these scripts follow

* Python 3, standard library only (no `pip install` needed).
* `bash` with `set -euo pipefail`, written for Git Bash on Windows but portable to Linux/macOS apart from hard-coded drive paths.
* Shell scripts that touch the donor archive are read-only with respect to it.
* Nothing here is destructive by default: no `rm -rf`, no `git` operations, no overwriting of the staged upstream APKs. Where a script overwrites a *build output*, it says so.
