# Validation checklist

For validating a build you did not produce, or one you built yourself before
installing it. Every step is a command you can run; none requires trusting this
documentation.

Use one `adb` binary for everything (the one in the Android SDK). Mixing versions
kills the adb server mid-session.

## 1. Identify the file

- [ ] `sha256sum repaired_browser.apk` matches the published hash
- [ ] `aapt2 dump badging repaired_browser.apk | head -4` shows
      `package: name='app.vanadium.universal'`, `versionName='158.0.8127.92.0'`,
      `minSdkVersion:'29'`, `targetSdkVersion:'36'`
- [ ] The file size matches the published size (347,647,479 bytes for the ARM64 build)

## 2. Verify the artifact is structurally sound

- [ ] `apksigner verify --print-certs repaired_browser.apk` → v3, certificate
      SHA-256 `8dcbb98f…88be` (or the release certificate, if one exists)
- [ ] `zipalign -c -P 16 -v 4 repaired_browser.apk` → `Verification succesful`
- [ ] `apkanalyzer dex packages --files classes.dex classes2.dex` → first DEX at
      65,536 method_ids, second well under the limit
- [ ] `unzip -p repaired_browser.apk lib/arm64-v8a/libchrome.so | sha256sum` equals
      the upstream library's hash
      (`18ffa9c855ae867b13e1741cc928447a4b47c915d1c2762a09630431740089c6`)

## 3. Verify the compatibility layer

- [ ] `python3 scripts/analysis/check_apiguard.py <tree>/smali_classes2/uv/repair/ApiGuard.smali`
      prints `ApiGuard.smali: OK`
- [ ] Spot-check three helpers by hand: each must jump to the *fallback* with
      `if-lt sdk, threshold, :old` and reach the platform call only after the test
- [ ] Confirm no helper's invoke uses fewer registers than its target descriptor
      requires (a `long`/`double` parameter is two registers)

## 4. Install

- [ ] Choose an environment: ARM64 hardware (preferred) or an emulator
- [ ] `adb install -r repaired_browser.apk` → `Success`
- [ ] Optionally `adb install -r repaired_config.apk`
- [ ] No `INSTALL_FAILED_*` errors; if any, record the exact code

## 5. Launch

- [ ] `adb logcat -c` then launch the app
- [ ] Process survives at least 40 s (`adb shell pidof app.vanadium.universal`)
- [ ] `cr_LibraryLoader: Successfully loaded native library` appears
- [ ] No `E AndroidRuntime` block in the buffer
- [ ] `Displayed app.vanadium.universal` appears (may take 20–40 s on software rendering)

## 6. Basic function

- [ ] A page loads over HTTPS
- [ ] A page with JavaScript executes it
- [ ] The three-dot menu opens
- [ ] Settings opens and renders
- [ ] Back navigation returns without a crash
- [ ] If the config package is installed: `…/Indexed Rules/38/227/Ruleset Data`
      exists at 9,091,424 bytes

## 7. Negative check (optional but valuable)

- [ ] Install a config package signed by a different key; the browser must log
      `not initializing parsing with unverified config package` and keep running

## 8. Record the result

Report: environment (device/AVD, Android version, API level, architecture), APK
hash, config installed or not, each step's outcome, and logcat excerpt for any
failure with the first `E AndroidRuntime` block intact.

Do not report a static check as a runtime result, and do not report an emulator
run as a device result.
