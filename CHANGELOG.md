# Changelog

All entries describe work that actually happened. There are no dated public
releases yet; entries below are development milestones, drawn from the project's
patch set, reports and build logs.

## Unreleased — first public repository

### Added
- Repository structure, documentation set, issue forms and checksum workflow.
- Preservation inventory and classification of the source workspace.
- Release-asset staging for the ARM64 APK and the config APK, with verified
  SHA-256 manifests.

### Changed
- Nothing in the artifacts. The APK and config APK are byte-identical to the
  builds produced on 2026-11-27.

## 2026-11-27 — ARM64 rebuild with all patches

- Rebuilt `repaired_browser.apk` (arm64) with R1–R17 (patches `06`–`22`):
  347,647,479 bytes, SHA-256 `1ff7e61ca93551bb4b1c6853d12974234716cba1dd2189a2412c8ed85d4f7781`.
- Verified `classes.dex` at 65,536 method_ids, `classes2.dex` at 18,245,
  `webapk8.dex` at 105, v3 signature, and `lib/arm64-v8a/libchrome.so`
  byte-identical to upstream.
- Added R17 (UI-insets API 30 guards, patch `22`) and folded it into the rebuild.

## 2026-11-27 — Dual-API runtime verification

- API 31 (`uv_api31`, x86_64): cold launch, local HTTP with JavaScript,
  `https://example.com`, app menu, settings screen, config ruleset installed,
  zero crashes.
- API 34 (`arena_test`, x86_64): config scenarios A–D including the wrong-signer
  negative control, plus clean-install ruleset and render verification.
- Fixed the generator's register-width bug (wide parameters) and the zero-argument
  invoke form; fixed the validator's receiver handling and `/range` parsing.

## 2026-11-26 — Bulk API guard pass (R6)

- `bulk_api_guard.py` rewrote API 32/33/34 call sites in one pass: 200 helpers,
  399 call sites, 148 files, thresholds derived from installed `android.jar` files.
- `check_apiguard.py` added as a build gate for register width.

## 2026-11-26 — Root cause established

- Force-close on Android 12 traced to R8 constant-folding at `minSdkVersion 34`:
  235 unguarded platform method references.
- The config-certificate hypothesis was disproved with a positive/negative control
  and closed; no trust-anchor change was made.

## 2026-11-26 — DEX ceiling resolved

- Established that `classes.dex` holds exactly 65,536 method_ids.
- Falsified the documented "move helpers to classes2.dex" fix by measurement.
- Adopted string-only substitution for the config identity and pin (zero
  method-ID cost), and call-site rewriting for future compatibility helpers.

## Earlier — analysis and strategy evaluation

- Staged and verified GrapheneOS donor APKs at a pinned commit.
- Static analysis of APK, DEX, ELF and resources; ten-approach strategy
  comparison; partial source build investigated and ruled out.
