# Android compatibility

## 1. The problem in one paragraph

Vanadium's APK is compiled against a recent Android SDK with `minSdkVersion 34`. Java code written as `if (Build.VERSION.SDK_INT >= 34) { api34(); }` is compiled by R8 with the knowledge that `SDK_INT` is always at least 34, so the comparison is treated as true, the branch disappears, and `api34()` remains as an unconditional call. The DEX is internally consistent — it simply contains calls that the platform cannot resolve on older devices. When the class verifier resolves such a call it throws `NoSuchMethodError`, and because the first one happens in `Application.attachBaseContext`, the process dies before any window exists.

Changing `minSdkVersion` in the manifest alone does not help. It changes what the installer will accept, not what the DEX contains. The guards are gone from the code, not from the configuration.

## 2. Scale of the problem

A scan of the decoded DEX against the platform `android.jar` files for API 31–34 (script `scripts/analysis/dex_api_method_scan.py`) produced:

| Metric | Value |
|---|---|
| Android API 32/33/34 methods referenced | 235 |
| Methods with a resolvable minimum API | 235 (0 unresolved) |
| Distribution | 3 × API 32, 82 × API 33, 150 × API 34 |
| Call sites rewritten | 399 |
| Generated helpers | 200 |
| Files touched | 148 |
| Constructor sites deliberately left unguarded | 20 |

The distribution matters: a single blanket guard at API 34 would be wrong for 85 of the methods, and would silently break behaviour on Android 12 and 13 that is actually available there.

## 3. API level targets

| Android | API | Status in this project |
|---|---:|---|
| 9 | 28 | Unsupported. The native library requires API 29; the manifest declares `minSdkVersion 29`. |
| 10 | 29 | Structurally supported (baseline `values/` resources, API 30 guards fall back), never run. |
| 11 | 30 | Same as above. |
| 12 | 31 | The primary target. Emulator-verified end to end. |
| 13 | 33 | Guards generated from `android-33/android.jar`; no API 33 runtime test was performed. |
| 14 | 34 | Emulator-verified end to end, used as the control platform. |
| 15+ | 35+ | Not established. |

`minSdkVersion 29` is not an arbitrary choice: below API 29 the native library cannot load because of missing platform symbols. The project reports it as a *native* API floor and treats anything under 30 as out of scope for runtime verification.

## 4. Which compatibility mechanisms exist

**Call redirection (`uv.repair.ApiGuard`, `uv.repair.*Compat`).** A call site is rewritten to a static helper with an identical register list. The helper performs the platform call only when the device is new enough, and otherwise returns a type-correct default (`null`, `0`, `0.0f`, or nothing for `void`). This is the only mechanism that can cover the 235 references without editing code flow.

**Inline constants.** Where the correct value on an older platform is knowable, the call is replaced by a constant. `Process.isSdkSandbox()` is the clearest case: a normal browser installation is never an SDK sandbox process, so `false` is correct everywhere, and using a constant also removes one `method_ids` entry from `classes.dex`.

**Block guards.** `new-instance`, `check-cast` and listener registration cannot be redirected — the class load happens before any call. These sites receive a short `SDK_INT` test that skips the block. Used for `AttachedSurfaceControl` listeners, `LocaleManager`, handwriting `Gesture` classes, `ValueAnimator.DurationScaleChangeListener`, `OnBackInvokedCallback` and similar.

**Resource qualification.** Upstream's single `values/` set refers to `@android:color/system_*` tokens that only exist on API 31+, and dynamic-colour styles that need API 34. Splitting them into `values/`, `values-v31/` and `values-v34/` makes resource resolution succeed on API 29–30 without changing the upstream look on newer versions.

**String substitution.** The config package name and its pinned certificate digest are string constants, changed at zero method-ID cost.

## 5. What is deliberately left broken

Twenty constructor call sites instantiate API 32/33/34 classes. A helper cannot fix them: the failure happens at `new-instance`, before any method of the new object is called. Each needs a hand-written block guard at the site. The project's policy is that no guard is added without a stack trace naming it, and none of these has appeared in a crash log. They are listed in [`known-limitations.md`](known-limitations.md).

This is a deliberate choice, not an oversight: adding twenty speculative guards would change control flow in code paths nobody has exercised, with no evidence that the change is correct.

## 6. Why the emulator results have limits

The two test AVDs are `x86_64`. They exercise the DEX, the resources, the manifest and the Android framework interaction — which is exactly where the compatibility problem lives, and where every repair was made. They do **not** exercise ARM64 code generation or the ARM64 native library.

Consequently:

* An `x86_64` pass is strong evidence that the DEX layer is correct on that API level.
* It is not evidence that the ARM64 APK launches on an ARM64 device.
* The ARM64 APK *does* install on the API-34 AVD, because that AVD advertises ARM64 through `libndk` translation, and it then crashes inside translated `libchrome.so` (`SIGSEGV_ACCERR` at `+0x65d95ac`, `paciasp`). This is a known artefact of binary translation and says nothing about ARM64 hardware.

## 7. Verifying a build's compatibility claims

Static, cheap checks that catch the failure mode this project exists to fix:

```bash
# 1. DEX method-ID budget: classes.dex must stay at or below 65,536
apkanalyzer dex packages --files classes.dex

# 2. Every generated helper must invoke its target with the correct register width
python3 scripts/analysis/check_apiguard.py <tree>/smali_classes2/uv/repair/ApiGuard.smali

# 3. Re-scan the assembled APK against the target platform jar to list any
#    remaining references above the target API level
python3 scripts/analysis/dex_api_method_scan.py <apk> <android.jar>
```

`dex_api_method_scan.py` takes exactly two arguments: an APK and an `android.jar`. It prints every platform member the APK references that is absent from that jar, which is the same signal the generator uses to decide thresholds.

Runtime checks require a device or emulator; see [`testing.md`](testing.md).
