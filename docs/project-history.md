# Project history

This is the chronology of the work as recorded in the project's own reports, patch files and logs. It is written from those artifacts, not from memory; where a claim depends on a specific file, the file is named.

Three different agents contributed in sequence, and the handovers between them are part of the record. Nothing here is attributed to a single author.

## Phase 1 — Donor acquisition and static analysis

The starting material was a GrapheneOS factory image plus the prebuilt Vanadium APKs published for it. The project staged:

* the factory image, verified by checksum and by SSH signature,
* the Vanadium browser, config and WebView APKs at a pinned commit,
* Chromium and Vanadium source references used for patch analysis.

Outputs from this phase: `extraction_report.md`, `apk_inventory.md`, `apk_reverse_engineering.md`, `environment_report.md`, `tool_inventory.md` (all in the original project's `08_REPORTS/`).

Static analysis established the facts the rest of the work depends on:

* The browser package is `app.vanadium.browser`; the config package is `app.vanadium.config` and is pinned to a GrapheneOS certificate digest.
* `classes.dex` contains exactly 65,536 `method_ids` — the `uint16` limit, with zero headroom.
* The native library is a normal Chromium `libchrome.so` with GrapheneOS build flags, and its JNI surface is unchanged from upstream Chromium.

## Phase 2 — Strategy evaluation

Ten candidate approaches were written up and compared (Strategy A–J in `08_REPORTS/`), from "install the official APK as-is" through "rebuild Chromium from source" to "hybrid config with a source-built browser".

Two conclusions from that phase still govern the project:

1. A full source build is the only way to produce a genuinely supportable browser, and it was ruled out of scope by the project's own constraint: do not rebuild Chromium.
2. Among binary-level routes, targeted DEX/smali repair is the only one that preserves the native engine while changing behaviour on older Android versions.

A partial source build was attempted and abandoned at the point where it became clear it would require a Chromium checkout of well over 100 GB and a toolchain the environment did not have.

## Phase 3 — First experimental builds and the DEX wall

An experimental build applied five patches: manifest `minSdk 29` and package identity, config trust retargeting, a `CustomOSApis` guard for API 31, notification/permission guards, and a `NotificationController` SDK-33 guard.

This is where the project hit the hard constraint. Apktool refused to build:

```
Unsigned short value out of range: 65537
```

The first documented fix — move two helper methods into a new class in `smali_classes2` — was measured and **falsified**. A `method_ids` table is the union of methods *defined and referenced* in that DEX, so moving a definition out while leaving call sites behind keeps the reference and changes nothing. Measured alternatives:

| Design | Δ `classes.dex` method_ids | Result |
|---|---|---|
| Helpers next to the call sites | +2 | overflow |
| Helpers in `classes2.dex`, call sites unchanged | +2 | overflow |
| One helper plus inlined logic | +1 | overflow |
| String-only substitution | 0 | fits |
| Helpers in `classes2.dex`, call sites *rewritten* | ≤ 0 | fits |

Class relocation was also tested and rejected: of 18,725 classes defined in `classes.dex`, none is referenced exclusively from `classes2.dex`, so no class can be moved without leaving an inbound `method_id` behind. Evidence: `dex_method_count_report.md` and the `dex_relocation_*.py` analysis scripts.

The adopted design for the config patch was therefore **string-only substitution**: change the expected config package name and the pinned certificate digest, both string constants. That preserves the pin's meaning at zero method-ID cost.

## Phase 4 — First runtime evidence, and a wrong hypothesis

The first installable build ran on Android 14 and failed on Android 12 with "keeps stopping". The initial hypothesis was that the configuration APK's certificate was being rejected.

That hypothesis was tested properly and **disproved**: on API 34 the ruleset was written to `Subresource Filter/Indexed Rules/38/227/Ruleset Data` (9,091,424 bytes, md5 `c34b3990…`), and a deliberately re-signed config package was still rejected. Both halves of a positive and negative control were needed to close the question. No trust-anchor change was made, and none was needed.

The actual cause was found in the DEX: the APK had been assembled with `minSdkVersion 34`, so R8 had constant-folded every `SDK_INT >= 32/33/34` guard and kept the newer-API call unconditionally. Scanning the DEX against the installed `android.jar` files found **235 such method references**. The first one reached during startup:

```
java.lang.NoSuchMethodError: No static method isSdkSandbox()Z in class Landroid/os/Process;
    at org.chromium.base.ApkInfo.<init>
    at org.chromium.base.ApkInfo.nativeReadyForFields
    at jpe.attachBaseContext
```

Each repair round surfaced exactly one new failure, because the process aborts at the first unguarded call. The captured chain, one file per round in the original project's `debugging/api31/`:

| Round | Exception | Top frame |
|---|---|---|
| 1 | `NoSuchMethodError` `Process.isSdkSandbox()` | `ApkInfo.<init>` |
| 2 | `NoSuchMethodError` `Display.getHdrSdrRatio()` | `DisplayAndroidManager` |
| 3 | same, now inside the helper — inverted branch sense | `uv.repair.DisplayCompat` |
| 4 | `NoSuchMethodError` `String.strip()` | `hy4.<init>` |
| 5 | same, inside the helper — same branch-sense bug | `uv.repair.ApiCompat` |
| 6 | `VerifyError` on generated helper class — register width | `uv.repair.ApiGuard` |

Rounds 3 and 5 are the same mistake twice: the helper that was meant to replace the API call *contained* the API call and branched to it on the wrong side of the version test. The resulting diagnostic rule is now standard in this project: if the crash frame is the helper itself, the branch is inverted; if it is the caller, the guard is missing.

## Phase 5 — From per-crash repairs to a bulk pass

The per-crash loop was replaced with a bulk rewriter. `repair/bulk_api_guard.py` walks every `invoke` in the decoded tree, resolves the target method's true minimum API level from the installed `android.jar`, and rewrites the call site to a generated helper. The final pass produced **200 helpers serving 399 call sites in 148 files** (3 API 32, 82 API 33, 150 API 34, 0 unresolved).

This phase also produced two code-generation bugs worth recording, because both were caught by tooling rather than by luck:

* **Register width.** A `long` or `double` parameter occupies two register slots. The first generator emitted one register per parameter, so a helper taking `(long)` invoked with `{p0}` — one register for a two-register value — and the verifier rejected the class. The corrected generator emits `invoke-<op>/range {p0 .. pN}` for every call, which removes the whole class of error.
* **Zero-argument static helpers.** The first attempt emitted `{p0 .. p-1}` for a no-argument method. Fixed to `invoke-static {}`.

The validator (`analysis/check_apiguard.py`) had two matching defects — it ignored the receiver register for instance methods and mis-parsed `/range` lists — so it reported correct helpers as broken. Both were fixed. The build now fails if the emitted invoke disagrees with the target descriptor.

Repairs R1–R16 were applied by that pipeline and each verified by a subsequent launch. Late in the work a seventeenth item (R17, UI-insets API 30 guards, patch `22`) was added and folded into the same rebuild.

## Phase 6 — Clean build and dual-API verification

A clean dual-architecture build (`--arch both --write-patches`) produced the x86_64 and ARM64 artifacts from the same patch set, and both were validated:

* `classes.dex` at 65,536 `method_ids`, `classes2.dex` at 18,245, `webapk8.dex` at 105.
* v3 signature, certificate `8dcbb98f…88be`.
* `libchrome.so` byte-identical to upstream for both architectures.
* `zipalign -P 16` clean.

Runtime verification on the x86_64 AVDs then passed end to end on API 31 (launch, local HTTP with JavaScript, `https://example.com`, app menu, settings screen, config ruleset installed, no crashes) and on API 34 (four config scenarios including the wrong-signer negative control, plus a clean-install ruleset and render check). The recorded results are in `tests/regression-results.md`.

## Phase 7 — ARM64 rebuild and this repository

The ARM64 artifact was rebuilt after R17 so that all 22 patches are in one binary:

| Property | Value |
|---|---|
| Path (original project) | `10_BUILDS/universal_m158/debugging/repaired_browser.apk` |
| Size | 347,647,479 bytes |
| SHA-256 | `1ff7e61ca93551bb4b1c6853d12974234716cba1dd2189a2412c8ed85d4f7781` |
| Built | 2026-11-27 22:23 |

It is structurally verified and has never been launched. Earlier project reports quote an older hash `c624b512…` for this file — that value belongs to the pre-R17 build and was superseded. Current values are in [`provenance.md`](provenance.md) and the repository's `checksums/`.

This repository is the next phase: publishing the work so that someone with ARM64 hardware can close the testing gap that the development environment could not.

## Who did what

| Phase | Contribution |
|---|---|
| Static analysis and strategy evaluation | First agent: donor verification, APK/DEX/ELF analysis, ten-strategy comparison, the falsified DEX fix |
| DEX-safe redesign and first experimental builds | Second agent: established the method-ID constraint empirically, adopted string-only substitution, produced the first installable APK |
| Runtime repair R1–R17, bulk generator, validator, dual-API verification, ARM64 rebuild | Third agent: root-caused the force-close, built the helper architecture and its tooling, ran the emulator verification and produced the deliverable artifacts |
| Repository preparation | This release effort: preservation, selection, documentation. No code, binary or patch was changed. |

The project's own reports are preserved in the source workspace; this repository documents them rather than replacing them.
