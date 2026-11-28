# Command reference

Every command used in this project, in the form it was actually run, with what
"good" looks like. Paths assume `ROOT` = the project root and `SDK` = the Android
SDK. On Windows use Git Bash and the SDK's `adb.exe` explicitly.

## Environment facts worth pinning

```bash
apktool --version                 # 3.0.3
java -version                     # 21.0.13.1
"$SDK/build-tools/35.0.0/aapt2.exe" version
"$SDK/platform-tools/adb.exe" version
```

Do not mix `adb` binaries. On this machine `adb` on `PATH` was v1.0.31 from
`C:\adb\adb.exe` while the SDK had a different version; switching between them kills
the adb server mid-install and produces confusing `INSTALL_FAILED_*` errors.

## Inspect an APK

```bash
aapt2 dump badging app.apk | head -6
#  package: name='app.vanadium.universal' versionCode='812709204' versionName='158.0.8127.92.0'
#  minSdkVersion:'29'
#  targetSdkVersion:'36'

apksigner verify --print-certs app.apk
#  Signer #1 certificate SHA-256 digest: <fingerprint>

zipalign -c -P 16 -v 4 app.apk
#  ends with: Verification succesful

apkanalyzer dex packages --files classes.dex classes2.dex | head
#  method_ids per DEX — the ceiling check

unzip -p app.apk lib/arm64-v8a/libchrome.so | sha256sum
#  native library identity
```

## Decode / encode

```bash
apktool d -f -o "$ROOT/03_VANADIUM/official_m158/working/browser_decoded" \
    "$ROOT/03_VANADIUM/official_m158/original/VanadiumBrowser.apk"

apktool b -f -o build/unsigned.apk <tree>
zipalign -p -f 4 build/unsigned.apk build/aligned.apk
apksigner sign --ks <keystore> --ks-pass pass:<pw> --out out.apk build/aligned.apk
```

`-p` on zipalign is what produces the 16 KiB page alignment that newer devices
expect; `zipalign -P 16 -c` verifies it.

## Compatibility scans

```bash
python3 09_SCRIPTS/analysis/dex_api_method_scan.py <apk> "$SDK/platforms/android-31/android.jar"
python3 09_SCRIPTS/analysis/dex_api_class_scan.py  <apk> "$SDK/platforms/android-31/android.jar"
```

Both take exactly two positional arguments. Output lists members/classes the APK
references that the jar does not contain — i.e. what will fail on that platform.

## Build

```bash
python3 09_SCRIPTS/build_universal_m158_repaired.py --arch arm64  --write-patches
python3 09_SCRIPTS/build_universal_m158_repaired.py --arch x86_64 --write-patches
python3 09_SCRIPTS/build_universal_m158_repaired.py --arch both   --write-patches
```

`--write-patches` re-emits the unified diffs into `10_BUILDS/universal_m158/patches/`.
Expect 5–9 minutes per architecture. **The redirected stdout is block-buffered**: an
empty log is normal. Watch the output file:

```bash
ls -la 10_BUILDS/universal_m158/debugging/repaired_browser.apk
```

Fast re-pack when only generated smali changed:

```bash
python3 09_SCRIPTS/repair/assemble_from_tree.py --arch arm64
```

## Validate generated helpers (mandatory before install)

```bash
python3 09_SCRIPTS/analysis/check_apiguard.py \
    "$ROOT/03_VANADIUM/official_m158/working/browser_arm64_repaired/smali_classes2/uv/repair/ApiGuard.smali"
# expected: ApiGuard.smali: OK   (exit 0)
```

Any `WIDTH mNN: ... needs X regs, emits Y` line means **do not install**; fix
`build_helper` in `repair/bulk_api_guard.py` first.

Manual spot check of the tricky cases:

```bash
awk '/^\.method public static m39\(/,/^\.end method/' <ApiGuard.smali>
# a single long parameter must invoke with {p0 .. p1}

awk '/^\.method public static m127\(/,/^\.end method/' <ApiGuard.smali>
# wide parameters must use /range with the full word span
```

## Emulator

```bash
"$SDK/emulator/emulator.exe" -avd uv_api31 -no-window -no-audio \
    -no-snapshot-save -gpu swiftshader_indirect -no-boot-anim &

"$SDK/platform-tools/adb.exe" wait-for-device
"$SDK/platform-tools/adb.exe" shell getprop sys.boot_completed   # 1, then wait ~10 s
```

Never run the API-31 and API-34 AVDs at the same time (memory). Both appear as
`emulator-5554`.

## Test

```bash
python3 09_SCRIPTS/testing/test_api31_launch.py --tag round3
#   --serial emulator-5554 --browser <apk> --config <apk>
#   --no-install      reuse what is already installed
#   --wait 60         longer poll window
#   --keep-running    leave the app up for manual UI checks

python3 09_SCRIPTS/testing/test_m158_runtime_matrix.py \
    --serial emulator-5554 --browser <apk> --cfg227 <apk> --cfg228 <apk> \
    --cfgbad <wrongsigner apk> --case all
```

## Read the evidence

```bash
"$SDK/platform-tools/adb.exe" logcat -d -b crash | head -60
"$SDK/platform-tools/adb.exe" logcat -d | grep -E "AndroidRuntime|cr_LibraryLoader|cr_VanadiumConfParser"
"$SDK/platform-tools/adb.exe" shell dumpsys activity activities | grep -i topResumedActivity
"$SDK/platform-tools/adb.exe" shell pidof app.vanadium.universal
```

`pidof` can match `ChromeMinidumpUploadJobService` and report a live pid for a dead
browser; confirm with `topResumedActivity`.

## Config ruleset

```bash
"$SDK/platform-tools/adb.exe" shell run-as app.vanadium.universal \
    ls -l "app_chrome/Subresource Filter/Indexed Rules/38/227/Ruleset Data"
# expected 9,091,424 bytes for ruleset 227

"$SDK/platform-tools/adb.exe" shell run-as app.vanadium.universal \
    md5sum "app_chrome/Subresource Filter/Indexed Rules/38/227/Ruleset Data"
# c34b3990f8f34502977c813cbd36aa8a
```

## Install

```bash
"$SDK/platform-tools/adb.exe" install -r app.apk
"$SDK/platform-tools/adb.exe" install --no-incremental app.apk    # when a previous install was incremental
"$SDK/platform-tools/adb.exe" uninstall app.vanadium.universal
```

An in-place **downgrade** (`install -r -d`) times out on API 34 for non-debuggable
packages; uninstall and reinstall instead.

## Verify a publishable artifact

```bash
sha256sum repaired_browser.apk
apksigner verify --print-certs repaired_browser.apk
zipalign -c -P 16 -v 4 repaired_browser.apk
unzip -p repaired_browser.apk lib/arm64-v8a/libchrome.so | sha256sum
cmp <(unzip -p repaired_browser.apk lib/arm64-v8a/libchrome.so) \
    <(unzip -p VanadiumBrowser.apk lib/arm64-v8a/libchrome.so) && echo IDENTICAL
```

## Repository checks

```bash
cd repository
sha256sum --check --strict checksums/SHA256SUMS.txt
ls -1 patches/*.patch | wc -l        # 22
```
