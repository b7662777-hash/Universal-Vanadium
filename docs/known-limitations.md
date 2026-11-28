# Known limitations

Everything in this document is unfinished work, not a caveat added for form. Each item states what is missing and what would resolve it.

## 1. No ARM64 device has ever run this build

The deliverable is an ARM64 APK, all runtime verification was on `x86_64` emulators, and the target device (Samsung Galaxy Tab A7, Android 12, ARM64) has never installed it. The APK passes every static check the project can perform — DEX budget, signature, alignment, native library identity — but static checks cannot prove that the Java layer behaves correctly under ARM64.

**Resolves it:** one launch on real hardware with `adb logcat` captured. That is the single most valuable contribution available to this project.

## 2. Twenty unguarded constructor sites

These instantiate classes or call members that do not exist below API 32/33/34. They cannot be repaired by call redirection, because the failure happens at `new-instance`, before any method call. Each needs a hand-written block guard at the site.

No crash has ever named one of these, so none has been touched. The project rule is that no guard is added without evidence.

| Class / member | API | Sites |
|---|---:|---:|
| `android.app.TaskDescription$Builder.<init>()V` | 33 | 3 |
| `android.credentials.CreateCredentialRequest$Builder.<init>(String,Bundle,Bundle)` | 34 | 2 |
| `android.credentials.Credential.<init>(String,Bundle)` | 34 | 1 |
| `android.credentials.CredentialOption$Builder.<init>(String,Bundle,Bundle)` | 34 | 3 |
| `android.credentials.GetCredentialRequest$Builder.<init>(Bundle)` | 34 | 2 |
| `android.graphics.HardwareBufferRenderer.<init>(HardwareBuffer)` | 34 | 1 |
| `android.graphics.Mesh.<init>(MeshSpecification,int,Buffer,int,ShortBuffer,RectF)` | 34 | 3 |
| `android.graphics.MeshSpecification$Attribute.<init>(int,int,String)` | 34 | 2 |
| `android.graphics.MeshSpecification$Varying.<init>(int,String)` | 34 | 1 |
| `android.graphics.text.LineBreakConfig$Builder.<init>()V` | 33 | 1 |
| `android.media.RouteListingPreference$Builder.<init>()V` | 34 | 1 |
| `android.media.RouteListingPreference$Item$Builder.<init>(String)` | 34 | 1 |
| `android.service.chooser.ChooserAction$Builder.<init>(Icon,CharSequence,PendingIntent)` | 34 | 1 |
| `android.text.BoringLayout.<init>(...)` | 33 | 1 |
| `android.view.MotionPredictor.<init>(Context)` | 34 | 1 |
| `android.view.accessibility.AccessibilityNodeInfo$CollectionItemInfo$Builder.<init>()V` | 34 | 2 |
| `android.view.autofill.VirtualViewFillInfo$Builder.<init>()V` | 33 | 1 |
| `android.view.inputmethod.EditorBoundsInfo$Builder.<init>()V` | 33 | 1 |
| `android.view.inputmethod.TextAppearanceInfo$Builder.<init>()V` | 33 | 1 |
| `android.widget.TextView.setLineHeight(IF)V` (method, not a constructor) | 34 | 1 |

Most of these are credential-manager, handwriting, mesh/graphics and autofill paths — features that are unlikely to be reached by ordinary browsing on Android 12 but will be reached if a user opens the corresponding UI.

**Resolves it:** a stack trace naming one. The guard pattern is in [`apk-engineering.md`](apk-engineering.md) §5.

## 3. Untested Android versions

| Version | API | State |
|---|---:|---|
| 9 | 28 | Unsupported by design: the native library needs API 29 |
| 10 | 29 | Resources and guards suggest support; never run |
| 11 | 30 | Same; API-30 guards added in R17 but never executed on API 30 |
| 13 | 33 | Guards generated from `android-33/android.jar`; never run |
| 15, 16, 17 | 35+ | Not established, not attempted |

Android 13 is the most probable gap: the API-33 method guards were derived statically and have only ever run on API 31 and 34.

**Resolves it:** launching on an API 29/30/33 emulator or device and reporting the result.

## 4. Browser features that were never exercised

The tested surface is: launch, a local HTTP page with JavaScript, one HTTPS page, the app menu, the settings screen, back navigation, and config ruleset installation. That is a small slice of a browser.

Untested in any way: downloads and the download manager, printing, file uploads, WebXR/VR, the credential manager, payment handlers, autofill, Password Manager, sync and sign-in flows, extensions, DevTools, tab groups and tab restore, incognito, media playback and media session, picture-in-picture, fullscreen video, cast, accessibility services, RTL layouts, multi-window and split-screen, foldables, keyboard/IME edge cases, and anything requiring Play Services.

Some of these may hit one of the unguarded constructors in §2. None has been proven to work.

## 5. No security equivalence with GrapheneOS

The native engine is preserved; the operating-system protections it was designed to sit inside are not. GrapheneOS `hardened_malloc`, kernel/SELinux dynamic-code restrictions, Verified Boot attestation and `CustomOSApis` behaviour do not travel with an APK. See [`security-model.md`](security-model.md).

**Resolves it:** nothing, at the APK level. This is a structural limitation of the approach.

## 6. Debug signing

The artifacts are signed with an Android debug certificate. Update integrity is therefore weak: another APK signed with the same debug identity would be accepted as an update by Android. This is the most serious defect of the artifacts as distributable software.

**Resolves it:** a dedicated release key, published fingerprint, and re-signed config package with an updated pin. Not done, because creating distribution keys is a decision for the project owner, not for a repository-preparation task.

## 7. Not reproducible as bytes

Patches and scripts describe the transformation completely, but the pipeline depends on a locally staged upstream APK and a machine-local keystore, and contains absolute paths. No clean-room rebuild has been attempted.

**Resolves it:** an independent build from a fresh upstream download in a different workspace, compared patch-by-patch rather than byte-by-byte.

## 8. No update path for Chromium security fixes

This port tracks one upstream build (158.0.8127.92.0). When Chromium fixes a security bug, this browser does not get the fix unless someone repeats the whole pipeline on a newer upstream. There is no automation for that, and no promise that it will happen.

## 9. Documentation provenance

The project's working reports were written incrementally during development and some contain stale values. Two known examples:

* `project_status.md` quotes SHA-256 `c624b512…` for the ARM64 APK; the current file is `1ff7e61c…` (rebuilt after the last patch).
* `regression_test_results.md` quotes SHA-256 `698c55c0…` for the x86_64 APK; the file on disk is `6988fe71…` (rebuilt after that report was written).

Where this repository quotes a hash, it is the value measured when this repository was prepared. See [`provenance.md`](provenance.md).

## 10. Single-maintainer project

There is one development line, no CI that builds the APK, no release process in use, and no second person who has independently reviewed the patch set against the binary. The repository is structured to make that review possible; it has not happened yet.
