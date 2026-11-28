# Patch set

Twenty-two unified diffs, copied byte-identically from the build pipeline's
`--write-patches` output. They are the reproducible record of what was applied to
the decoded upstream APK: the pipeline writes the diff for each step immediately
after applying it, so the patches match the binary.

Two naming conventions are in play: the patch files are numbered `01`–`22` in
application order, while the project's internal repair identifiers are `R1`–`R17`
(patch `06` = R1, patch `22` = R17). Both are given below.

Patches apply to the decoded tree, not to the APK. Paths inside the diffs are
relative to the apktool output directory (`smali/` = `classes.dex`,
`smali_classes2/` = `classes2.dex`, `res/` = resources).

## Index

| # | File | Repair | Purpose | Target files | Evidence / reason | `classes.dex` impact | Status |
|---|---|---|---|---|---|---|---|
| 01 | `01_manifest_min29_and_identity.patch` | — | Change package identity to `app.vanadium.universal` and declare `minSdkVersion 29` | `AndroidManifest.xml`, `apktool.yml` | Upstream declares `minSdkVersion 34`, which prevents installation on Android 12; the native library itself only requires 29 | none | Applied, validated |
| 02 | `02_hybrid_config_fallback_and_cert_pin.patch` | — | Retarget the config package name and pinned certificate digest | `smali/t63.smali` (string constants only) | Config package identity changed; pin must match the new signer. String-only design chosen because `classes.dex` has no method-ID headroom | none (string_ids, not method_ids) | Applied, validated (wrong-signer config still rejected) |
| 03 | `03_custom_os_api31_location_guard.patch` | — | Guard a `CustomOSApis` reflective lookup below API 31 | `smali/xo3.smali` | GrapheneOS-only class; `NoClassDefFoundError` risk on stock Android 12 | none | Applied |
| 04 | `04_permission_util_lna_notif_bluetooth_guards.patch` | — | Guard Local Network Access, notification and Bluetooth permission paths | `smali/…/PermissionUtil*`, notification helpers | API 33/34 permission constants absent below those levels | none | Applied |
| 05 | `05_notification_controller_sdk33_guard.patch` | — | Guard API-33 notification APIs | notification controller smali | API 33 addition | none | Applied |
| 06 | `06_apkinfo_is_sdk_sandbox_api34_guard.patch` | R1 | Replace `Process.isSdkSandbox()` with constant `false` (3 sites) | `smali/org/chromium/base/ApkInfo.smali`, `smali_classes2/…/BrowserStartupControllerImpl.smali`, `smali_classes2/…/ProxyChangeListener.smali` | `NoSuchMethodError` at `ApkInfo.<init>` during `attachBaseContext` on API 31 — the first startup crash | **−1** (65,536 → 65,535) | Applied, runtime-verified |
| 07 | `07_display_hdrsdr_api34_guards.patch` | R2 | `Display.getHdrSdrRatio()` behind `DisplayCompat` (5 sites) | `smali_classes2/wlb.smali`, `ulb.smali`, `…/DisplayAndroidManager.smali`, generated `uv/repair/DisplayCompat.smali` | `NoSuchMethodError: getHdrSdrRatio` during `Activity.attachBaseContext` | neutral (rewritten to helper) | Applied, runtime-verified |
| 08 | `08_api33_34_animation_contrast_guards.patch` | R3 | Animation duration scale and contrast APIs behind `AnimCompat` (4 sites) | `smali/eqe.smali`, `ql0.smali`, `xv4.smali` | `NoMethodError: ValueAnimator.getDurationScale` at startup | neutral | Applied, runtime-verified |
| 09 | `09_java11_string_api33_guards.patch` | R4 | `String.strip()` / `isBlank()` behind `ApiCompat` (5 sites) | `smali/hy4.smali`, `foa.smali`, `vz5.smali`, `wz5.smali`, `uue.smali` | `NoSuchMethodError: String.strip()` — Java 11 method, API 33 | neutral | Applied, runtime-verified |
| 10 | `10_task_description_api34_guard.patch` | R5 | `TaskDescription` builder colouring below API 34 | `…/SettingsActivity.smali`, `…/CustomTabActivity.smali` | API 34 constructor path | neutral | Applied, runtime-verified |
| 11 | `11_bulk_api32_34_guards.patch` | R6 | Bulk rewrite of every API 32/33/34 method reference: 200 helpers, 399 call sites, 148 files | 148 smali files + generated `uv/repair/ApiGuard.smali` | 235 references found by scanning the DEX against `android-31..34/android.jar`; each is a latent `NoSuchMethodError` | neutral to negative (references move out) | Applied, runtime-verified; 5.8 MB, the largest patch |
| 12 | `12_resource_api31_34_dynamic_colors.patch` | R7 | Split 105 Material 3 `system_*` colour tokens and 2 dynamic styles into `values/`, `values-v31/`, `values-v34/` | `res/values/colors.xml`, `styles.xml`, `res/values-v31/*`, `res/values-v34/*` | aapt2 collapsed upstream's qualifiers at `minSdk 34`; tokens do not resolve on API 29–30 | none | Applied, runtime-verified |
| 13 | `13_overlay_transform_api32_guard.patch` | R8 | Isolate `AttachedSurfaceControl$OnBufferTransformHintChangedListener` (API 32) | `smali_classes2/…/WindowAndroid.smali`, `hna.smali`, generated `OverlayTransformCompat` / `OverlayTransformV32` / `TransformListenerProxy` | Interface does not exist on API 31; `VerifyError`/`NoClassDefFoundError` risk during window creation | neutral (new classes in `classes2.dex`) | Applied, runtime-verified |
| 14 | `14_back_invoked_api33_guard.patch` | R9 | Guard `OnBackAnimationCallback` registration at API 34 | `smali/n03.smali`, `vfa.smali` | R8 folded AndroidX's `SDK_INT` guard | neutral | Applied, runtime-verified |
| 15 | `15_contrast_change_api34_guard.patch` | R10 | Isolate `UiModeManager$ContrastChangeListener` (API 34) | `smali_classes2/o3.smali`, `r3.smali`, `ba0.smali`, generated `ContrastChangeCompat` (+2 classes) | Interface absent below 34, referenced by `check-cast` | neutral | Applied, runtime-verified |
| 16 | `16_locale_manager_api33_guard.patch` | R11 | Route `android.app.LocaleManager` through `LocaleManagerCompat` | `smali/o60.smali`, `m60.smali`, `c30.smali`, `h3c.smali`, `jpe.smali` | `check-cast LocaleManager` (API 33) fails below 33; `LocaleList` fallbacks used | neutral | Applied, runtime-verified |
| 17 | `17_input_stream_readallbytes_compat.patch` | R12 | Replace `InputStream.readAllBytes()` (API 33 / Java 9) | `smali/qrh.smali` (`cr_VanadiumConfParser`), generated `StreamCompat` | Without this the config ruleset fails to parse on API 31 | neutral | Applied, verified by ruleset installation (9,091,424 B) |
| 18 | `18_accessibility_action_api30_34_guards.patch` | R13 | Inline-guard API 30–34 `AccessibilityAction` static fields | `smali/w2.smali` (`<clinit>`) | Static field references resolve at class init; absent fields throw | neutral (inline guards) | Applied, verified by `uiautomator dump` |
| 19 | `19_handwriting_gesture_api34_guard.patch` | R14 | Isolate API-34 stylus handwriting `Gesture` classes and `Set.of` | `smali/zc3.smali` (`onCreateInputConnection`), generated `HandwritingCompat` | `const-class` of API-34 classes on API 31 | neutral | Applied, runtime-verified |
| 20 | `20_app_menu_back_callback_api33_guard.patch` | R15 | Isolate `OnBackInvokedCallback` (API 33) in the menu/popup back handler | `smali/fq6.smali`, `hq6.smali`, `sq6.smali`, generated `BackCallbackCompat` | The 3-dot menu path implements the interface directly | neutral | Applied, runtime-verified (menu opens) |
| 21 | `21_duration_scale_listener_api33_guard.patch` | R16 | Isolate `ValueAnimator$DurationScaleChangeListener` (API 33) | `smali/my.smali`, `eqe.smali`, `jy.smali`, generated `DurationScaleCompat` | `MaterialButton` inflation in the menu failed | neutral | Applied, runtime-verified (menu + Settings) |
| 22 | `22_ui_insets_api30_guards.patch` | R17 | Guard R8-folded API-30 `WindowInsetsController` / `WindowMetrics` calls, keeping upstream fallback branches | `smali/oih.smali` | R8 stripped the API-30 guards but left fallback branches (`getRootWindowInsets`, `getSystemUiVisibility`) unreachable | neutral to slightly negative (one method gains a register) | Applied; included in the final ARM64 build |

## Reading the DEX-impact column

"neutral" means the call site now targets a helper in `classes2.dex`; the platform
method's entry leaves `classes.dex` and the helper's entry appears only in
`classes2.dex`. "−1" means a reference was replaced by a constant. No patch adds a
method reference to `classes.dex`; that is a hard requirement, not a preference —
see [`../docs/dex-compatibility.md`](../docs/dex-compatibility.md).

## What is not in this patch set

* The 20 unguarded constructor sites. They need hand-written block guards and no
  crash has justified one yet. List: [`../docs/known-limitations.md`](../docs/known-limitations.md) §2.
* Any change to the native library, the permission set, the sandbox declarations
  or certificate validation. None was made.
* The generated helper sources are inside patches `07`–`22` where they were
  created (the pipeline diffs new files too). `uv/repair/ApiGuard.smali` itself is
  generated from a template by `scripts/repair/bulk_api_guard.py` and appears in
  patch `11`.

## Reproducing the patch application

```bash
python3 scripts/build_universal_m158_repaired.py --arch arm64 --write-patches
```

`--write-patches` re-emits these files from the run, so a rebuild's patches can be
diffed against the ones here. They should be identical for an unchanged pipeline.
