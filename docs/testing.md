# Testing

## 1. What was tested, and where

All runtime testing was performed on `x86_64` Android emulators. No ARM64 device has run the artifacts.

| Environment | Android | API | Architecture | Role |
|---|---|---:|---|---|
| AVD `uv_api31` | 12 | 31 | `x86_64` | Primary compatibility target |
| AVD `arena_test` | 14 | 34 | `x86_64` | Control platform: prove repairs did not break the newest tested level |

Both AVDs use `google_apis` system images. They are never run simultaneously (memory).

The ARM64 APK does install on the API-34 AVD because that image advertises ARM64 through `libndk` binary translation; it then crashes inside translated `libchrome.so` (`SIGSEGV_ACCERR` at `+0x65d95ac`). That crash is an artefact of translation and is explicitly excluded from the results as evidence about real hardware.

## 2. Results

Full table with observations: [`../tests/regression-results.md`](../tests/regression-results.md). Summary:

### Android 12 (API 31)

| Check | Result |
|---|---|
| Cold launch, process survival ≥ 40 s | Pass — `TotalTime: 2264 ms`, 6 processes alive |
| Native library load | Pass — `cr_LibraryLoader: Successfully loaded native library` |
| Local HTTP page with JavaScript | Pass — rendered, `JS executed OK` inside a sandboxed renderer |
| `https://example.com` | Pass — page rendered |
| Three-dot menu, Settings screen, Back | Pass — no crash buffer entries |
| Config 227 ruleset installed | Pass — `Ruleset Data`, 9,091,424 bytes |

### Android 14 (API 34)

| Case | Setup | Result |
|---|---|---|
| A | Browser alone | Pass — runs, logs unverified-config warning (expected) |
| B | Browser + matching config 227 | Pass — no warnings, no crashes |
| C | Browser + config signed by wrong key | Pass — config refused, browser keeps running |
| D | Config 228 installed over 227 | Pass — upgrade applied |
| Clean verify | Fresh install, cold launch, render | Pass — ruleset 9,091,424 bytes, page rendered, zero crashes |

One sub-case failed for an infrastructure reason and is recorded as such: an in-place *downgrade* (`adb install -r -d`) from config 228 to 227 timed out at 300 s on API 34 because of the platform's downgrade restriction. A clean uninstall/reinstall verified the same behaviour.

## 3. What was not tested

| Area | Status |
|---|---|
| ARM64 hardware launch | Never performed |
| Android 10 (29), 11 (30), 13 (33) | Never run |
| Android 15+ (35+) | Never run |
| Deep browser flows (payments, credential manager, WebXR, printing, downloads, enterprise policy, extensions, sync) | Not exercised |
| Long-running stability, memory pressure, tab counts | Not measured |
| Accessibility, RTL, multi-window, foldables | Not exercised |
| Security properties (site isolation enforcement, certificate error handling) | Not actively tested; site isolation was observed as process separation only |
| Upgrade/downgrade paths between this build's own versions | Only the config package was tested |

The reported pass results cover exactly the flows listed in §2 and nothing more.

## 4. Test harness

| Script | Purpose | Arguments |
|---|---|---|
| `scripts/testing/test_api31_launch.py` | Boot the API-31 AVD if needed, install browser + config, launch, poll the process for 40 s, write logcat and crash buffers | `--serial`, `--tag`, `--browser`, `--config`, `--no-install`, `--wait`, `--keep-running` |
| `scripts/testing/test_m158_runtime_matrix.py` | API-34 scenario matrix A–D plus clean verify | `--serial`, `--browser`, `--cfg227`, `--cfg228`, `--cfgbad`, `--case`, `--trace-out` |
| `scripts/testing/test_m158_avd.py` | Earlier single-scenario AVD harness | see file header |
| `scripts/testing/detect_device.sh` | Enumerate connected devices and API levels | none |

The harness writes logcat, crash buffer and exit information per run. Those captures are not in this repository (they contain machine paths and device identifiers); the summarized results are.

## 5. Reproducing a runtime check

```bash
# 1. Start an API-31 AVD headless
$ANDROID_SDK/emulator/emulator -avd uv_api31 -no-window -no-audio \
    -no-snapshot-save -gpu swiftshader_indirect -no-boot-anim &

# 2. Wait for boot
adb wait-for-device
adb shell getprop sys.boot_completed   # expect 1, then wait ~10 s

# 3. Install and launch, capturing evidence
python3 scripts/testing/test_api31_launch.py --tag mytest --wait 60
```

Use one `adb` binary consistently. On the development machine, `adb` on `PATH` and the one in the Android SDK were different versions, and mixing them killed the adb server mid-install.

## 6. Reading a failure

| Symptom | Likely cause |
|---|---|
| `NoSuchMethodError` at startup, frame is browser code | A platform method the scan missed; add it to the reference list and rebuild |
| `NoSuchMethodError`, frame is `uv.repair.*` | The helper's branch sense is inverted |
| `VerifyError: Rejecting invocation, expected N argument registers` | The helper's invoke uses parameter count instead of register width |
| `NoClassDefFoundError` on a `new-instance` | One of the 20 unguarded constructor sites |
| Process alive, no `Displayed` line | Slow software rendering; wait longer before concluding failure |
| Install fails | Wrong `adb` binary, or signature conflict with an existing install of the same package |

## 7. What a useful test report contains

Android version and API level, device model, CPU architecture, browser version and SHA-256 of the APK, whether the config package was installed, the exact steps, the expected and actual result, and `adb logcat -d` output with personal data removed. See the issue template.
