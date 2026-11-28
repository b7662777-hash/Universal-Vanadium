# Build process

This document describes how the released artifacts were produced, and what someone else can and cannot reproduce from this repository.

## 1. Honest summary first

* The **transformation** is fully described by `patches/` and `scripts/`. It can be reviewed line by line.
* The **exact bytes** are not reproducible from this repository alone. The pipeline consumes a locally staged upstream APK and signs with a machine-local debug keystore, and the scripts contain absolute paths from the development workspace.
* No independent clean-room build has been performed. This repository does not claim bit-reproducibility.

## 2. Toolchain used

| Tool | Version used |
|---|---|
| Python | 3.x |
| apktool | 3.0.3 |
| Java | 21.0.13.1 |
| Android SDK build-tools | aapt2 2.19, apksigner 0.9, zipalign |
| Platform jars | `android-31`, `-32`, `-33`, `-34`, `-36` under the Android SDK |
| Host | Windows, Git Bash |

`apktool` and the platform `android.jar` files are the two dependencies that actually matter: the generator reads the jars to derive API thresholds, and apktool does the decode/encode.

## 3. Inputs

| Input | Where it came from |
|---|---|
| `VanadiumBrowser.apk` (arm64) | GitLab `grapheneos/platform_external_vanadium`, commit `c0c4d1857b76a…`, path `prebuilt/arm64/VanadiumBrowser.apk` |
| `VanadiumConfig.apk` | same commit, config prebuilt |
| `VanadiumWebView.apk` | same commit; staged for analysis, not used |
| `android.jar` per API level | local Android SDK |

Upstream checksums as recorded in the project's own `SHA256SUMS.txt`:

```
702ab8bf065c3790df2a632523ce4af673f18ab633eadbda9bd4915bc367d2a9  VanadiumBrowser.apk
67552e4ed14f01fad5bccaf193e0d0d5f384ef94fb8fafa308b3cbfa690583b7  VanadiumWebView.apk
859af201df06d0fa2e698496f1a14b959be173f14da81cf15036df7f6d8df42a  VanadiumConfig.apk
```

The current artifacts were **not** built from a fresh download. They were built from the APKs already staged in the development workspace on 2026-11-26, which were verified at staging time. A rebuild from a fresh download is a reasonable first contribution but has not been done.

## 4. Pipeline

The pipeline is `scripts/build_universal_m158_repaired.py`. It imports the earlier `build_universal_m158_dexsafe.py` for shared steps (decode, patch application, assembly, signing).

```
stage upstream APK
        │
        ▼
apktool decode  ──►  smali/, smali_classes2/, res/, AndroidManifest.xml
        │
        ▼
patch 01  manifest identity + minSdk 29
patch 02  config package name + certificate pin (string constants only)
patch 03–05  CustomOSApis guard, permission/LNA guards, notification SDK-33 guard
patch 06–22  R1–R17 runtime repairs (see patches/README.md)
        │
        ▼
generator: 235 API 32/33/34 references  ──►  200 helpers in classes2.dex,
                                             399 call sites rewritten
        │
        ▼
apktool build  ──►  zipalign -P 16  ──►  apksigner (v3)  ──►  output APK
        │
        ▼
self-checks: method_ids, libchrome.so identity, signature, alignment, DEX parity
```

Each patch is also written out as a unified diff into `patches/` when `--write-patches` is passed, so the record matches what was applied.

Command as used:

```bash
python3 scripts/build_universal_m158_repaired.py --arch arm64 --write-patches
```

Output path in the development workspace: `10_BUILDS/universal_m158/debugging/repaired_browser.apk`.

When only a generated helper changed, a full rebuild is unnecessary:

```bash
python3 scripts/repair/assemble_from_tree.py --arch arm64
```

This re-packs the existing decoded tree, re-aligns and re-signs, in a fraction of the time.

## 5. Path assumptions

The scripts were written for one workspace layout and contain absolute paths, for example:

```python
ROOT = Path(r"r:\Vanadium Port")
```

That is deliberate. The scripts are published **byte-identically to the versions that produced the artifacts**, so that the record is trustworthy. Making them portable would mean editing the files, which would break the correspondence between repository content and build evidence.

To use them elsewhere, copy the scripts, adjust the module-level path constants, and keep the edits visible in your own fork. Do not expect a stranger's first run to succeed unmodified.

## 6. What is not in this repository

* The upstream APKs and donor images. Redistribution of those is a licensing question this project has not resolved; they are publicly downloadable from GrapheneOS anyway.
* Decoded APK trees (tens of thousands of files, most of them upstream content).
* Build logs, device logs and screenshots (contain machine paths and device identifiers).
* The signing keystore. Never published.

## 7. Verifying a build

The checks the pipeline performs are the ones worth repeating:

```bash
# DEX budget
apkanalyzer dex packages --files classes.dex classes2.dex | head

# generated helper correctness
python3 scripts/analysis/check_apiguard.py <tree>/smali_classes2/uv/repair/ApiGuard.smali

# native library identity (compare against upstream APK's copy)
unzip -p repaired_browser.apk lib/arm64-v8a/libchrome.so | sha256sum

# signature
apksigner verify --print-certs repaired_browser.apk

# alignment
zipalign -c -P 16 -v 4 repaired_browser.apk
```

## 8. Timings observed

| Step | Time |
|---|---|
| Full ARM64 rebuild (decode, patch, encode, sign) | 5–9 minutes |
| Re-pack from an existing tree (`assemble_from_tree.py`) | under 2 minutes |
| `check_apiguard.py` on the generated class | about 2 seconds |
| API-31 launch test including AVD boot | 2–4 minutes |

A full rebuild's stdout is block-buffered when redirected, so a log file can remain empty for minutes while the build is progressing. Judge progress by the output APK's modification time, not by log size.
