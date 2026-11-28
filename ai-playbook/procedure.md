# Procedure: from upstream APK to a verified artifact

Written for this project's layout. `${ROOT}` is the project root; `${SDK}` is the
Android SDK. Expected outputs are given so you can tell a step worked.

## 0. Before you touch anything

```bash
cd "$ROOT"
sha256sum -c 03_VANADIUM/official_m158/original/SHA256SUMS.txt
```

Expected: every line `OK`. If an upstream hash differs, stop — you are not working
from the APK this project's patches assume.

Record the toolchain, because apktool and build-tools versions change output:

```bash
apktool --version          # 3.0.3 here
java -version              # 21 here
"${SDK}/build-tools/35.0.0/aapt2.exe" version
```

## 1. Confirm the compatibility problem exists

Decode, then scan the DEX against the `android.jar` of the target API level:

```bash
apktool d -f -o 03_VANADIUM/official_m158/working/browser_decoded \
   03_VANADIUM/official_m158/original/VanadiumBrowser.apk

python3 09_SCRIPTS/analysis/dex_api_method_scan.py \
   03_VANADIUM/official_m158/original/VanadiumBrowser.apk \
   "${SDK}/platforms/android-31/android.jar"
```

Expected: a list of platform members the APK calls that do not exist at the target
level. In this project that was 235 references. If the list is empty, the APK is
already compatible and the rest of this procedure does not apply.

Class-level companion, which finds constructor and `check-cast` hazards:

```bash
python3 09_SCRIPTS/analysis/dex_api_class_scan.py <apk> "${SDK}/platforms/android-31/android.jar"
```

## 2. Confirm the DEX budget before designing anything

```bash
apkanalyzer dex packages --files classes.dex classes2.dex | head
```

Expected here: first DEX at 65,536 `method_ids`. **Write the number down.** Every
design decision depends on it. If the first DEX has headroom, the problem is much
easier; if it is at the ceiling, only reference-removing or reference-moving
repairs are available.

## 3. Reproduce the crash

Install the unmodified-but-repacked APK on the lowest target API and capture the
first `E AndroidRuntime` block:

```bash
python3 09_SCRIPTS/testing/test_api31_launch.py --tag round0
sed -n '1,40p' 10_BUILDS/universal_m158/debugging/api31/round0_api31_crash.txt
```

Expected: a `NoSuchMethodError` (or `VerifyError`, or `NoClassDefFoundError`) with a
top frame in browser code. That frame is your first repair target. Do not fix
anything you cannot name.

## 4. Repair loop (one exception per build)

For each crash:

1. Identify the class/method from the top frame.
2. Decide the mechanism: call redirection (usual), inline constant (when the value is
   knowable), block guard (`new-instance`/`check-cast`/interface), or resource split.
3. Implement it — via a repair module in `09_SCRIPTS/repair/`, never by hand-editing
   the tree, so it is reproducible.
4. Rebuild, validate, install, launch.

```bash
python3 09_SCRIPTS/build_universal_m158_repaired.py --arch x86_64 --write-patches
python3 09_SCRIPTS/analysis/check_apiguard.py \
   03_VANADIUM/official_m158/working/browser_x86_64_repaired/smali_classes2/uv/repair/ApiGuard.smali
python3 09_SCRIPTS/testing/test_api31_launch.py --tag roundN
```

Expected after each successful round: a *different* first exception, or survival.
When the process survives and logcat shows
`cr_LibraryLoader: Successfully loaded native library`, the Java layer is clean
enough to render.

Rebuilds take 5–9 minutes; the log is buffered, so judge progress by the APK mtime:

```bash
ls -la 10_BUILDS/universal_m158/debugging/repaired_browser-x86_64.apk
```

If only a generated helper changed, use the fast path:

```bash
python3 09_SCRIPTS/repair/assemble_from_tree.py --arch x86_64
```

## 5. Bulk pass

Before fixing the last few crashes one by one, run the bulk rewriter so all
remaining references are handled in one build:

```bash
python3 09_SCRIPTS/repair/bulk_api_guard.py     # invoked by the build pipeline as R6
```

Expected output: `N helpers, M call sites in K files`, with a min-API histogram and
`0 unresolved`. Verify the count is plausible relative to step 1's scan. Then
**validate before installing** — this is where a generator bug turns into a
`VerifyError`:

```bash
python3 09_SCRIPTS/analysis/check_apiguard.py <tree>/smali_classes2/uv/repair/ApiGuard.smali
# must print: ApiGuard.smali: OK   (exit 0)
```

Spot-check by hand, in the generated file:

* a helper taking one `long` must invoke with `{p0 .. p1}`
* a helper taking a receiver plus a `long` must invoke with `{p0 .. p2}`
* a zero-argument static helper must invoke with `{}`
* the fallback must be reached by `if-lt sdk, threshold, :old`

## 6. Resources

If the app fails at inflation or a colour/style does not resolve, split the
version-qualified resources:

```bash
python3 09_SCRIPTS/repair/resource_api_compat.py
```

Expected: `values/` baseline, `values-v31/` mapped `system_*` tokens,
`values-v34/` dynamic styles. Check no token is defined twice for the same
qualifier.

## 7. Functional verification on the target API

```bash
python3 09_SCRIPTS/testing/test_api31_launch.py --tag final --wait 60 --keep-running
```

Then, on the running emulator: load a local HTTP page with JavaScript, load
`https://example.com`, open the three-dot menu, open Settings, press Back, and
confirm the crash buffer is empty:

```bash
"${SDK}/platform-tools/adb.exe" logcat -d -b crash
```

Config check:

```bash
"${SDK}/platform-tools/adb.exe" shell run-as app.vanadium.universal \
    ls -l "app_chrome/Subresource Filter/Indexed Rules/38/227/Ruleset Data"
```

Expected: 9,091,424 bytes for this ruleset version.

## 8. Regression on the highest supported API

```bash
python3 09_SCRIPTS/testing/test_m158_runtime_matrix.py \
    --serial emulator-5554 \
    --browser 10_BUILDS/universal_m158/debugging/repaired_browser-x86_64.apk \
    --cfg227  10_BUILDS/universal_m158/debugging/repaired_config.apk \
    --cfg228  10_BUILDS/universal_m158/experiments/UniversalVanadiumConfig-228-upgrade-exp.apk \
    --cfgbad  10_BUILDS/universal_m158/debugging/config_227_wrongsigner.apk \
    --case all
```

Expected: cases A–D pass; the wrong-signer config is refused with
`not initializing parsing with unverified config package`, and the ruleset is still
applied. This proves the repairs did not regress the newer platform.

## 9. Build the deliverable architecture

Only after the target API passes:

```bash
python3 09_SCRIPTS/build_universal_m158_repaired.py --arch arm64 --write-patches
```

Verify, in this order:

```bash
apksigner verify --print-certs 10_BUILDS/universal_m158/debugging/repaired_browser.apk
zipalign -c -P 16 -v 4 10_BUILDS/universal_m158/debugging/repaired_browser.apk
unzip -p 10_BUILDS/universal_m158/debugging/repaired_browser.apk lib/arm64-v8a/libchrome.so | sha256sum
# must equal the upstream APK's libchrome.so hash
sha256sum 10_BUILDS/universal_m158/debugging/repaired_browser.apk
```

Then update the recorded hashes everywhere they appear — reports, README, release
notes. A stale hash is how a reader loses trust in the whole document set.

## 10. Hand over honestly

State:

* what was tested (API level, architecture, device or emulator, flows)
* what was not tested (other APIs, other architectures, deep features)
* the remaining unguarded sites
* the signing identity and what it means for update integrity

If the artifact has never run on the target architecture, say so first, not last.
