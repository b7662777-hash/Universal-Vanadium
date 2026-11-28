# Troubleshooting

## Installation

**"App not installed" / `INSTALL_FAILED_UPDATE_INCOMPATIBLE`**
The device already has a package with this name signed by a different key. Uninstall the existing `app.vanadium.universal` first, or install a build signed with the same key.

**`INSTALL_FAILED_NO_MATCHING_ABIS`**
The build is `arm64-v8a` and the device is not ARM64. The x86_64 build exists only for emulator testing and is not distributed.

**`INSTALL_FAILED_OLDER_SDK`**
The device runs Android below API 29. The native library cannot load there; this is not fixable at the APK level.

**Install hangs, or `adb` stops responding**
Two `adb` binaries are probably in use. Pick one (the one inside the Android SDK) and use it for every command in the session. Mixing versions kills the server mid-install.

**Verification fails after download**
Compare against `SHA256SUMS.txt` from the same release. A mismatch means the download is corrupt or was modified; do not install it.

## Launch

**App closes immediately on Android 12–13**
Look at the first `E AndroidRuntime` block in logcat and note the top frame:

| Top frame | Meaning |
|---|---|
| Browser code (`org.chromium.*`, obfuscated class names) | An unguarded platform call the scan did not catch |
| `uv.repair.*` | A generated helper branched the wrong way, or the guard is missing |
| `<init>` of an `android.credentials.*`, `android.graphics.*` class | One of the 20 unguarded constructor sites |

Include the exception and the first five frames in an issue; that is enough to identify the fix.

**App starts but shows a blank page**
Software-rendered emulators can take 20–40 seconds after launch to paint. Check for a `Displayed app.vanadium.universal` line before concluding it is broken.

**App runs, but adblock does not work**
The configuration package is not installed, or is signed with a different key. Logcat shows:

```
W cr_VanadiumConfParser: not initializing parsing with unverified config package
```

Install the config APK from the same release. The browser is designed to keep working without it.

**App works on Android 14 but not on Android 12**
That is the exact class of defect this project fixed; if it recurs after a rebase on newer upstream, the new APK was probably built with a high `minSdkVersion` again, and the guard set needs regenerating.

## Build

**`Unsigned short value out of range: 65537` from apktool**
A patch added a method reference to `classes.dex`, which is at the 65,536 `method_ids` ceiling. Move the reference to `classes2.dex` or make it a constant. See [`dex-compatibility.md`](dex-compatibility.md).

**`VerifyError: Rejecting invocation, expected N argument registers`**
A generated helper invokes its target with the wrong register width — usually because a `long`/`double` parameter was counted as one register. Run `scripts/analysis/check_apiguard.py` on the generated helper class; it re-derives the width from the target descriptor.

**`NoSuchMethodError` only when the helper is reached**
The helper's branch is inverted. `if-ge sdk, threshold, :real` must guard the platform call; `if-lt` must go to the fallback.

**Build log stays empty for minutes**
The pipeline's stdout is block-buffered when redirected. Watch the output APK's modification time instead.

**Build fails inside `apktool` with a resource error**
The resource split (`values/`, `values-v31/`, `values-v34/`) is order-sensitive. Confirm the three directories exist and that no token is defined twice for the same qualifier.

## Testing

**Emulator boots but `adb shell getprop sys.boot_completed` returns nothing**
The device is still booting. The property only appears near the end of boot; wait, then add ~10 seconds.

**The ARM64 APK installs on the API-34 emulator and then crashes with `SIGSEGV` in `libchrome.so`**
Expected. That AVD advertises ARM64 through `libndk` translation, and translated native code crashes. It says nothing about ARM64 hardware. Test ARM64 on ARM64.

**`adb install -r -d` times out when downgrading**
API 34 restricts in-place downgrades. Uninstall and reinstall instead.

## Reporting

If none of the above matches, open an issue with: Android version and API level, device model, CPU architecture, browser version and APK SHA-256, config package installed or not, the steps, expected vs actual result, and logcat with personal data removed.
