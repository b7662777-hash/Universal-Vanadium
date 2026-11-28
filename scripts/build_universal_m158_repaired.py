#!/usr/bin/env python3
"""UNIVERSAL VANADIUM - M158 runtime repair build.

Applies the five audited compatibility patches plus the runtime repair patches
discovered by on-device testing, then assembles/aligned/signs a *separate*
repaired APK set under 10_BUILDS/universal_m158/debugging/.

The existing experimental APKs in 10_BUILDS/universal_m158/experiments/ are
never touched.

Repair patches
--------------
R1  smali/org/chromium/base/ApkInfo.smali
    `android.os.Process.isSdkSandbox()` is API 34. The APK was compiled with
    minSdk 34, so R8 constant-folded the `SDK_INT >= 34` guard away and left an
    unconditional call. On Android 12 (API 31) that throws

        java.lang.NoSuchMethodError: No static method isSdkSandbox()Z
            at org.chromium.base.ApkInfo.<init>
            at org.chromium.base.ApkInfo.nativeReadyForFields
            at jpe.attachBaseContext

    which kills the process during Application.attachBaseContext ("App keeps
    stopping"). Every Android 10-13 device is affected.

    Repaired by loading the constant 0 (false) instead of calling the API-34
    method. Chrome itself is never an SDK sandbox process, so the value is
    semantically correct on every API level, and the change *removes* one
    method reference (classes.dex method_ids 65536 -> 65535), which is the only
    direction that is safe at the 65536 ceiling.
"""

from __future__ import annotations

import argparse
import difflib
import importlib.util
import sys
from pathlib import Path

ROOT = Path(r"r:\Vanadium Port")
BASE_SCRIPT = ROOT / "09_SCRIPTS/build_universal_m158_dexsafe.py"


def load_base():
    spec = importlib.util.spec_from_file_location("uv_dexsafe", BASE_SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


B = load_base()
log = B.log
run = B.run

REPAIR_OUT = ROOT / "10_BUILDS/universal_m158/debugging"
PATCH_DIR = ROOT / "10_BUILDS/universal_m158/patches"

# base tree -> (patched tree, output apk name)
ARCHES = {
    "arm64": (ROOT / "03_VANADIUM/official_m158/working/browser_decoded",
              ROOT / "03_VANADIUM/official_m158/working/browser_arm64_repaired",
              REPAIR_OUT / "repaired_browser.apk"),
    "x86_64": (ROOT / "03_VANADIUM/official_m158/working/browser_x86_64_decoded",
               ROOT / "03_VANADIUM/official_m158/working/browser_x86_64_repaired",
               REPAIR_OUT / "repaired_browser-x86_64.apk"),
}


def repair_r1_apkinfo_is_sdk_sandbox(tree: Path) -> list[str]:
    """Replace all API-34 Process.isSdkSandbox() calls with constant false."""
    changed: list[str] = []

    rel = "smali/org/chromium/base/ApkInfo.smali"
    fp = tree / rel
    text = fp.read_text(encoding="utf-8")
    old = (
        "    invoke-static {}, Landroid/os/Process;->isSdkSandbox()Z\n"
        "\n"
        "    .line 42\n"
        "    .line 43\n"
        "    .line 44\n"
        "    move-result v4\n"
    )
    new = (
        "    # repair R1: Process.isSdkSandbox() is API 34; R8 folded the guard\n"
        "    # away at minSdk 34 -> NoSuchMethodError on Android 10-13.\n"
        "    # A normal Chrome install is never an SDK sandbox process.\n"
        "    const/4 v4, 0x0\n"
        "\n"
        "    .line 42\n"
        "    .line 43\n"
        "    .line 44\n"
    )
    fp.write_text(B.replace_once(text, old, new, "R1 ApkInfo isSdkSandbox"), encoding="utf-8", newline="\n")
    changed.append(rel)

    for rel2, reg, line_nums in (
        ("smali_classes2/org/chromium/content/browser/BrowserStartupControllerImpl.smali", "v1",
         "    .line 34\n    .line 35\n    .line 36\n"),
        ("smali_classes2/org/chromium/net/ProxyChangeListener.smali", "v3",
         "    .line 23\n    .line 24\n    .line 25\n"),
    ):
        fp2 = tree / rel2
        t2 = fp2.read_text(encoding="utf-8")
        old2 = f"    invoke-static {{}}, Landroid/os/Process;->isSdkSandbox()Z\n\n{line_nums}    move-result {reg}\n"
        new2 = f"    const/4 {reg}, 0x0\n\n{line_nums}"
        fp2.write_text(B.replace_once(t2, old2, new2, f"R1 {rel2} isSdkSandbox"), encoding="utf-8", newline="\n")
        changed.append(rel2)

    log("  repair R1: Process.isSdkSandbox() -> const/4 false (3 sites, DEX-safe)")
    return changed


DISPLAY_COMPAT = "smali_classes2/uv/repair/DisplayCompat.smali"

DISPLAY_COMPAT_SRC = '''.class public final Luv/repair/DisplayCompat;
.super Ljava/lang/Object;
.source "uv-repair"


# Runtime repair for API-34 display APIs removed by R8 guard folding at
# minSdk 34. On Android 10-13 these methods do not exist and an unguarded call
# throws NoSuchMethodError (observed: FATAL EXCEPTION in wlb.f ->
# DisplayAndroidManager.a during Activity.attachBaseContext).

.method public static available(Landroid/view/Display;)Z
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x22

    if-lt v0, v1, :old

    invoke-virtual {p0}, Landroid/view/Display;->isHdrSdrRatioAvailable()Z

    move-result v0

    return v0

    :old
    const/4 v0, 0x0

    return v0
.end method


.method public static ratio(Landroid/view/Display;)F
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x22

    if-lt v0, v1, :old

    invoke-virtual {p0}, Landroid/view/Display;->getHdrSdrRatio()F

    move-result v0

    return v0

    :old
    # 1.0f == SDR: identical to what Display reports when no HDR headroom exists
    const/high16 v0, 0x3f800000

    return v0
.end method
'''

# (file, register holding the Display, api-34 method) -> compat method name
DISPLAY_SITES = [
    ("smali_classes2/wlb.smali", "v3", "isHdrSdrRatioAvailable", "available", "Z"),
    ("smali_classes2/wlb.smali", "v3", "getHdrSdrRatio", "ratio", "F"),
    ("smali_classes2/ulb.smali", "v1", "isHdrSdrRatioAvailable", "available", "Z"),
    ("smali_classes2/ulb.smali", "v1", "getHdrSdrRatio", "ratio", "F"),
    ("smali_classes2/org/chromium/ui/display/DisplayAndroidManager.smali", "p1",
     "isHdrSdrRatioAvailable", "available", "Z"),
]


def repair_r2_display_hdr_sdr(tree: Path) -> list[str]:
    """Route API-34 Display HDR/SDR calls through an SDK-guarded helper."""
    helper = tree / DISPLAY_COMPAT
    helper.parent.mkdir(parents=True, exist_ok=True)
    helper.write_text(DISPLAY_COMPAT_SRC, encoding="utf-8", newline="\n")

    changed = [DISPLAY_COMPAT]
    per_file: dict[str, str] = {}
    for rel, reg, method, name, ret in DISPLAY_SITES:
        fp = tree / rel
        text = per_file.get(rel) or fp.read_text(encoding="utf-8")
        old = f"invoke-virtual {{{reg}}}, Landroid/view/Display;->{method}(){ret}"
        new = f"invoke-static {{{reg}}}, Luv/repair/DisplayCompat;->{name}(Landroid/view/Display;){ret}"
        text = B.replace_once(text, old, new, f"R2 {rel} {method}")
        per_file[rel] = text
    for rel, text in per_file.items():
        (tree / rel).write_text(text, encoding="utf-8", newline="\n")
        changed.append(rel)

    log(f"  repair R2: Display HDR/SDR API-34 calls routed via compat helper "
        f"({len(DISPLAY_SITES)} sites)")
    return changed


ANIM_COMPAT = "smali_classes2/uv/repair/ApiCompat.smali"

ANIM_COMPAT_SRC = '''.class public final Luv/repair/ApiCompat;
.super Ljava/lang/Object;
.source "uv-repair"


# Runtime repair for API-33/34 framework calls whose Build.VERSION guards R8
# removed when the APK was compiled with minSdk 34.

.method public static durationScale()F
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x21

    if-ge v0, v1, :new

    const/high16 v0, 0x3f800000

    return v0

    :new
    invoke-static {}, Landroid/animation/ValueAnimator;->getDurationScale()F

    move-result v0

    return v0
.end method


.method public static contrast(Landroid/app/UiModeManager;)F
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x22

    if-ge v0, v1, :new

    const/4 v0, 0x0

    return v0

    :new
    invoke-virtual {p0}, Landroid/app/UiModeManager;->getContrast()F

    move-result v0

    return v0
.end method


.method public static strip(Ljava/lang/String;)Ljava/lang/String;
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x21

    if-ge v0, v1, :new

    invoke-virtual {p0}, Ljava/lang/String;->trim()Ljava/lang/String;

    move-result-object v0

    return-object v0

    :new
    invoke-virtual {p0}, Ljava/lang/String;->strip()Ljava/lang/String;

    move-result-object v0

    return-object v0
.end method


.method public static isBlank(Ljava/lang/String;)Z
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x21

    if-ge v0, v1, :new

    invoke-virtual {p0}, Ljava/lang/String;->trim()Ljava/lang/String;

    move-result-object v0

    invoke-virtual {v0}, Ljava/lang/String;->isEmpty()Z

    move-result v0

    return v0

    :new
    invoke-virtual {p0}, Ljava/lang/String;->isBlank()Z

    move-result v0

    return v0
.end method
'''

ANIM_SITES = [
    ("smali/eqe.smali", "invoke-static {}, Landroid/animation/ValueAnimator;->getDurationScale()F",
     "invoke-static {}, Luv/repair/ApiCompat;->durationScale()F", "durationScale"),
    ("smali/ql0.smali", "invoke-virtual {v9}, Landroid/app/UiModeManager;->getContrast()F",
     "invoke-static {v9}, Luv/repair/ApiCompat;->contrast(Landroid/app/UiModeManager;)F", "contrast"),
    ("smali/xv4.smali", "invoke-virtual {v3}, Landroid/app/UiModeManager;->getContrast()F",
     "invoke-static {v3}, Luv/repair/ApiCompat;->contrast(Landroid/app/UiModeManager;)F", "contrast"),
    ("smali_classes2/r3.smali", "invoke-virtual {v1}, Landroid/app/UiModeManager;->getContrast()F",
     "invoke-static {v1}, Luv/repair/ApiCompat;->contrast(Landroid/app/UiModeManager;)F", "contrast"),
]


def repair_r3_api33_34_misc(tree: Path) -> list[str]:
    """ValueAnimator.getDurationScale (API 33), UiModeManager.getContrast (API 34)."""
    fp = tree / ANIM_COMPAT
    fp.parent.mkdir(parents=True, exist_ok=True)
    fp.write_text(ANIM_COMPAT_SRC, encoding="utf-8", newline="\n")
    changed = [ANIM_COMPAT]
    per_file: dict[str, str] = {}
    for rel, old, new, label in ANIM_SITES:
        t = per_file.get(rel) or (tree / rel).read_text(encoding="utf-8")
        t = B.replace_once(t, old, new, f"R3 {rel} {label}")
        per_file[rel] = t
    for rel, t in per_file.items():
        (tree / rel).write_text(t, encoding="utf-8", newline="\n")
        changed.append(rel)
    log(f"  repair R3: API33/34 animation+contrast calls routed via compat helper "
        f"({len(ANIM_SITES)} sites)")
    return changed


STRING_SITES = [
    ("smali/hy4.smali", "invoke-virtual {v3}, Ljava/lang/String;->strip()Ljava/lang/String;",
     "invoke-static {v3}, Luv/repair/ApiCompat;->strip(Ljava/lang/String;)Ljava/lang/String;"),
    ("smali/foa.smali", "invoke-virtual {p0}, Ljava/lang/String;->isBlank()Z",
     "invoke-static {p0}, Luv/repair/ApiCompat;->isBlank(Ljava/lang/String;)Z"),
    ("smali/foa.smali", "invoke-virtual {v2}, Ljava/lang/String;->isBlank()Z",
     "invoke-static {v2}, Luv/repair/ApiCompat;->isBlank(Ljava/lang/String;)Z"),
    ("smali/vz5.smali", "invoke-virtual {v2}, Ljava/lang/String;->isBlank()Z",
     "invoke-static {v2}, Luv/repair/ApiCompat;->isBlank(Ljava/lang/String;)Z"),
    ("smali/wz5.smali", "invoke-virtual {p7}, Ljava/lang/String;->isBlank()Z",
     "invoke-static {p7}, Luv/repair/ApiCompat;->isBlank(Ljava/lang/String;)Z"),
]


def repair_r4_string_java11(tree: Path) -> list[str]:
    """String.strip()/isBlank() are API 33; R8 removed the guard at minSdk 34."""
    per_file: dict[str, str] = {}
    for rel, old, new in STRING_SITES:
        t = per_file.get(rel) or (tree / rel).read_text(encoding="utf-8")
        t = B.replace_once(t, old, new, f"R4 {rel} {old.split(';->')[1]}")
        per_file[rel] = t
    for rel, t in per_file.items():
        (tree / rel).write_text(t, encoding="utf-8", newline="\n")
    log(f"  repair R4: Java-11 String APIs routed via compat helper "
        f"({len(STRING_SITES)} sites)")
    return sorted(per_file)


def repair_r5_task_description(tree: Path) -> list[str]:
    """ActivityManager$TaskDescription$Builder is API 33+.

    On Android 10-12 (API 29-32) the class does not exist, so `new-instance`
    throws NoClassDefFoundError. Skip the recents-description colouring across
    all 3 instantiation sites (`uue.smali`, tablet/desktop `SettingsActivity`,
    and `CustomTabActivity`); nothing else in those methods depends on it.
    """
    changed: list[str] = []

    rel_uue = "smali/uue.smali"
    fp = tree / rel_uue
    t = fp.read_text(encoding="utf-8")
    t = B.replace_once(
        t,
        "    new-instance p0, Landroid/app/ActivityManager$TaskDescription$Builder;",
        "    sget v1, Landroid/os/Build$VERSION;->SDK_INT:I\n"
        "\n"
        "    const/16 v2, 0x22\n"
        "\n"
        "    if-lt v1, v2, :uv_td_old\n"
        "\n"
        "    new-instance p0, Landroid/app/ActivityManager$TaskDescription$Builder;",
        "R5 task description guard (uue)",
    )
    t = B.replace_once(
        t,
        "    invoke-virtual {p1, p0}, Landroid/app/Activity;->setTaskDescription("
        "Landroid/app/ActivityManager$TaskDescription;)V\n"
        "\n"
        "    .line 85\n"
        "    .line 86\n"
        "    .line 87\n"
        "    :cond_2\n",
        "    invoke-virtual {p1, p0}, Landroid/app/Activity;->setTaskDescription("
        "Landroid/app/ActivityManager$TaskDescription;)V\n"
        "\n"
        "    .line 85\n"
        "    .line 86\n"
        "    .line 87\n"
        "    :uv_td_old\n"
        "    :cond_2\n",
        "R5 task description label (uue)",
    )
    fp.write_text(t, encoding="utf-8", newline="\n")
    changed.append(rel_uue)

    rel_sa = "smali/org/chromium/chrome/browser/settings/SettingsActivity.smali"
    fp_sa = tree / rel_sa
    t_sa = B.replace_once(
        fp_sa.read_text(encoding="utf-8"),
        "    .line 626\n"
        "    new-instance v3, Landroid/app/ActivityManager$TaskDescription$Builder;",
        "    .line 626\n"
        "    sget v3, Landroid/os/Build$VERSION;->SDK_INT:I\n"
        "\n"
        "    const/16 v4, 0x21\n"
        "\n"
        "    if-lt v3, v4, :cond_10\n"
        "\n"
        "    new-instance v3, Landroid/app/ActivityManager$TaskDescription$Builder;",
        "R5 task description guard (SettingsActivity)",
    )
    fp_sa.write_text(t_sa, encoding="utf-8", newline="\n")
    changed.append(rel_sa)

    rel_cta = "smali/org/chromium/chrome/browser/customtabs/CustomTabActivity.smali"
    fp_cta = tree / rel_cta
    t_cta = fp_cta.read_text(encoding="utf-8")
    t_cta = B.replace_once(
        t_cta,
        "    .line 21\n"
        "    new-instance v2, Landroid/app/ActivityManager$TaskDescription$Builder;",
        "    .line 21\n"
        "    sget v2, Landroid/os/Build$VERSION;->SDK_INT:I\n"
        "\n"
        "    const/16 v3, 0x21\n"
        "\n"
        "    if-lt v2, v3, :uv_cta_td_old\n"
        "\n"
        "    new-instance v2, Landroid/app/ActivityManager$TaskDescription$Builder;",
        "R5 task description guard (CustomTabActivity)",
    )
    t_cta = B.replace_once(
        t_cta,
        "    invoke-virtual {p0, v1}, Landroid/app/Activity;->setTaskDescription("
        "Landroid/app/ActivityManager$TaskDescription;)V\n"
        "\n"
        "    .line 39\n"
        "    .line 40\n"
        "    .line 41\n"
        "    iget-object v1, p0, Lh31;->U1:Lr31;\n",
        "    invoke-virtual {p0, v1}, Landroid/app/Activity;->setTaskDescription("
        "Landroid/app/ActivityManager$TaskDescription;)V\n"
        "\n"
        "    .line 39\n"
        "    .line 40\n"
        "    .line 41\n"
        "    :uv_cta_td_old\n"
        "    iget-object v1, p0, Lh31;->U1:Lr31;\n",
        "R5 task description label (CustomTabActivity)",
    )
    fp_cta.write_text(t_cta, encoding="utf-8", newline="\n")
    changed.append(rel_cta)

    log("  repair R5: API<33/34 skips TaskDescription.Builder colouring (3 sites)")
    return changed


MISSING_REFS = ROOT / "10_BUILDS/universal_m158/debugging/api32_34_added_methods.txt"


def repair_r6_bulk_api_guards(tree: Path) -> list[str]:
    """Route every remaining API 32/33/34 method call through a guarded helper."""
    sys.path.insert(0, str(ROOT / "09_SCRIPTS"))
    from repair import bulk_api_guard as bulk

    refs = [ln.strip() for ln in MISSING_REFS.read_text(encoding="utf-8").splitlines()
            if ln.strip().startswith("L") and "->" in ln]
    changed = bulk.apply(tree, refs, log=log)
    sys.path.insert(0, str(ROOT / "09_SCRIPTS/analysis"))
    from analysis import check_apiguard
    rc = check_apiguard.main(tree / "smali_classes2/uv/repair/ApiGuard.smali")
    if rc != 0:
        raise AssertionError("ApiGuard.smali failed validation")
    return changed


def repair_r7_dynamic_color_resources(tree: Path) -> list[str]:
    """Split minSdk-34-collapsed system_* colors into values/, values-v31/, values-v34/."""
    sys.path.insert(0, str(ROOT / "09_SCRIPTS"))
    from repair import resource_api_compat
    return resource_api_compat.apply(tree, log=log)


def repair_r8_overlay_transform_listener(tree: Path) -> list[str]:
    """Isolate API-32 OnBufferTransformHintChangedListener behind OverlayTransformCompat."""
    sys.path.insert(0, str(ROOT / "09_SCRIPTS"))
    from repair import overlay_transform_compat
    return overlay_transform_compat.apply(tree, log=log)


def repair_r9_back_invoked_guard(tree: Path) -> list[str]:
    """Guard API-34 OnBackAnimationCallback setup in n03.c."""
    sys.path.insert(0, str(ROOT / "09_SCRIPTS"))
    from repair import back_invoked_compat
    return back_invoked_compat.apply(tree, log=log)


def repair_r10_contrast_listener(tree: Path) -> list[str]:
    """Isolate API-34 UiModeManager$ContrastChangeListener behind ContrastChangeCompat."""
    sys.path.insert(0, str(ROOT / "09_SCRIPTS"))
    from repair import contrast_change_compat
    return contrast_change_compat.apply(tree, log=log)


def repair_r11_locale_manager(tree: Path) -> list[str]:
    """Isolate API-33 android.app.LocaleManager behind LocaleManagerCompat."""
    sys.path.insert(0, str(ROOT / "09_SCRIPTS"))
    from repair import locale_manager_compat
    return locale_manager_compat.apply(tree, log=log)


def repair_r12_stream_read_all_bytes(tree: Path) -> list[str]:
    """Replace Java 9 InputStream.readAllBytes() in qrh.a with StreamCompat."""
    sys.path.insert(0, str(ROOT / "09_SCRIPTS"))
    from repair import stream_compat
    return stream_compat.apply(tree, log=log)


def repair_r13_accessibility_actions(tree: Path) -> list[str]:
    """Guard API 30-34 AccessibilityAction static field reads in w2.<clinit>."""
    sys.path.insert(0, str(ROOT / "09_SCRIPTS"))
    from repair import accessibility_action_compat
    return accessibility_action_compat.apply(tree, log=log)


def repair_r14_handwriting_gestures(tree: Path) -> list[str]:
    """Isolate API-34 stylus handwriting Gesture classes in zc3.onCreateInputConnection."""
    sys.path.insert(0, str(ROOT / "09_SCRIPTS"))
    from repair import handwriting_gesture_compat
    return handwriting_gesture_compat.apply(tree, log=log)


def repair_r15_menu_back_callback(tree: Path) -> list[str]:
    """Isolate API-33 OnBackInvokedCallback in fq6/hq6/sq6 popup/menu controller."""
    sys.path.insert(0, str(ROOT / "09_SCRIPTS"))
    from repair import back_callback_compat
    return back_callback_compat.apply(tree, log=log)


def repair_r16_duration_scale_listener(tree: Path) -> list[str]:
    """Isolate API-33 ValueAnimator$DurationScaleChangeListener in eqe/jy."""
    sys.path.insert(0, str(ROOT / "09_SCRIPTS"))
    from repair import duration_scale_compat
    return duration_scale_compat.apply(tree, log=log)


def repair_r17_ui_insets_api30(tree: Path) -> list[str]:
    """Guard R8-folded API-30 WindowMetrics/WindowInsetsController calls in oih."""
    sys.path.insert(0, str(ROOT / "09_SCRIPTS"))
    from repair import ui_insets_api30_compat
    return ui_insets_api30_compat.apply(tree, log=log)


REPAIRS = [
    ("06_apkinfo_is_sdk_sandbox_api34_guard.patch", repair_r1_apkinfo_is_sdk_sandbox),
    ("07_display_hdrsdr_api34_guards.patch", repair_r2_display_hdr_sdr),
    ("08_api33_34_animation_contrast_guards.patch", repair_r3_api33_34_misc),
    ("09_java11_string_api33_guards.patch", repair_r4_string_java11),
    ("10_task_description_api34_guard.patch", repair_r5_task_description),
    ("11_bulk_api32_34_guards.patch", repair_r6_bulk_api_guards),
    ("12_resource_api31_34_dynamic_colors.patch", repair_r7_dynamic_color_resources),
    ("13_overlay_transform_api32_guard.patch", repair_r8_overlay_transform_listener),
    ("14_back_invoked_api33_guard.patch", repair_r9_back_invoked_guard),
    ("15_contrast_change_api34_guard.patch", repair_r10_contrast_listener),
    ("16_locale_manager_api33_guard.patch", repair_r11_locale_manager),
    ("17_input_stream_readallbytes_compat.patch", repair_r12_stream_read_all_bytes),
    ("18_accessibility_action_api30_34_guards.patch", repair_r13_accessibility_actions),
    ("19_handwriting_gesture_api34_guard.patch", repair_r14_handwriting_gestures),
    ("20_app_menu_back_callback_api33_guard.patch", repair_r15_menu_back_callback),
    ("21_duration_scale_listener_api33_guard.patch", repair_r16_duration_scale_listener),
    ("22_ui_insets_api30_guards.patch", repair_r17_ui_insets_api30),
]

# files a repair rewrites, snapshotted so the recorded diff is exact
REPAIR_PRE_FILES = [
    "smali/org/chromium/base/ApkInfo.smali",
    "smali_classes2/wlb.smali",
    "smali_classes2/ulb.smali",
    "smali_classes2/org/chromium/ui/display/DisplayAndroidManager.smali",
    "smali/eqe.smali",
    "smali/ql0.smali",
    "smali/xv4.smali",
    "smali/hy4.smali",
    "smali/foa.smali",
    "smali/vz5.smali",
    "smali/wz5.smali",
    "smali/uue.smali",
    "smali/org/chromium/chrome/browser/settings/SettingsActivity.smali",
    "smali/org/chromium/chrome/browser/customtabs/CustomTabActivity.smali",
    "smali/oih.smali",
    "smali_classes2/r3.smali",
    DISPLAY_COMPAT,
    ANIM_COMPAT,
    "res/values/colors.xml",
    "res/values/styles.xml",
    "res/values-v31/colors.xml",
    "res/values-v31/styles.xml",
    "res/values-v34/colors.xml",
    "res/values-v34/styles.xml",
    "smali_classes2/org/chromium/ui/base/WindowAndroid.smali",
    "smali_classes2/hna.smali",
    "smali_classes2/uv/repair/OverlayTransformCompat.smali",
    "smali_classes2/uv/repair/OverlayTransformV32.smali",
    "smali_classes2/uv/repair/TransformListenerProxy.smali",
    "smali/n03.smali",
    "smali/vfa.smali",
    "smali_classes2/org/chromium/content/browser/BrowserStartupControllerImpl.smali",
    "smali_classes2/org/chromium/net/ProxyChangeListener.smali",
    "smali_classes2/o3.smali",
    "smali_classes2/ba0.smali",
    "smali_classes2/uv/repair/ContrastChangeCompat.smali",
    "smali_classes2/uv/repair/ContrastChangeV34.smali",
    "smali_classes2/uv/repair/ContrastListenerProxy.smali",
    "smali/o60.smali",
    "smali/m60.smali",
    "smali/c30.smali",
    "smali/h3c.smali",
    "smali/jpe.smali",
    "smali_classes2/uv/repair/LocaleManagerCompat.smali",
    "smali_classes2/uv/repair/LocaleManagerV33.smali",
    "smali/qrh.smali",
    "smali_classes2/uv/repair/StreamCompat.smali",
    "smali/w2.smali",
    "smali_classes2/zc3.smali",
    "smali_classes2/uv/repair/HandwritingCompat.smali",
    "smali_classes2/uv/repair/HandwritingV34.smali",
    "smali_classes2/fq6.smali",
    "smali_classes2/hq6.smali",
    "smali_classes2/sq6.smali",
    "smali_classes2/uv/repair/BackCallbackCompat.smali",
    "smali_classes2/uv/repair/BackCallbackV33.smali",
    "smali_classes2/uv/repair/BackCallbackProxy.smali",
    "smali/jy.smali",
    "smali_classes2/uv/repair/DurationScaleCompat.smali",
    "smali_classes2/uv/repair/DurationScaleV33.smali",
]


def write_patch_multi(patch_name: str, rels: list[str], pre_dir: Path, mod_dir: Path) -> None:
    B.record_patch(pre_dir, mod_dir, rels, PATCH_DIR / patch_name)


def build_arch(arch: str, write_patches: bool) -> Path:
    base_dec, mod_dec, out_apk = ARCHES[arch]
    log(f"\n[{arch}] regenerate patched tree (p1-p5)")
    B.apply_all_patches(base_dec, mod_dec, write_patches=False)

    # snapshot only the files a repair touches, so the recorded diff is exact
    pre_copy = mod_dec.parent / f"_repair_pre_{arch}"
    for rel in REPAIR_PRE_FILES:
        src = mod_dec / rel
        dst = pre_copy / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.exists():  # a repair may introduce a brand-new file
            dst.write_bytes(src.read_bytes())
        elif dst.exists():
            dst.unlink()

    log(f"[{arch}] apply runtime repairs")
    for patch_name, fn in REPAIRS:
        files = fn(mod_dec)
        if write_patches:
            write_patch_multi(patch_name, files, pre_copy, mod_dec)

    log(f"[{arch}] assemble / align / sign -> {out_apk.name}")
    raw = mod_dec.parent / f"_{arch}_rep_unsigned.apk"
    ali = mod_dec.parent / f"_{arch}_rep_aligned.apk"
    B.build_and_sign(mod_dec, raw, ali, out_apk)
    raw.unlink(missing_ok=True)
    ali.unlink(missing_ok=True)
    log(f"  built {out_apk} ({out_apk.stat().st_size} B)")

    log(f"[{arch}] verify DEX limits / alignment / signature / native lib")
    B.verify_dex_limits(out_apk)
    B.verify_alignment(out_apk)
    info = B.verify_apk(out_apk)
    log(f"  v2={info['v2']} v3={info['v3']} cert={info['cert_sha256']}")
    if info["cert_sha256"].replace(":", "").lower() != B.DEBUG_CERT_SHA256:
        raise AssertionError("repaired APK is not signed with the pinned debug cert")

    # native engine must still be bit-identical to the source it was built from.
    # The official donor APK ships arm64 only; the x86_64 tree derives from the
    # previously verified experimental APK, so compare against that.
    import hashlib
    import zipfile

    entry = f"lib/{'arm64-v8a' if arch == 'arm64' else 'x86_64'}/libchrome.so"
    if arch == "arm64":
        ref_apk = B.ORIG / "VanadiumBrowser.apk"
    else:
        ref_apk = B.EXP / "UniversalVanadium-m158-x86_64-exp.apk"
    with zipfile.ZipFile(ref_apk) as zo:
        orig_so = hashlib.sha256(zo.read(entry)).hexdigest()
    with zipfile.ZipFile(out_apk) as zn:
        new_so = hashlib.sha256(zn.read(entry)).hexdigest()
    if orig_so != new_so:
        raise AssertionError(f"{entry} changed: {orig_so} != {new_so}")
    log(f"  {entry} identical to official: {orig_so[:16]}")

    return out_apk


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arch", choices=("arm64", "x86_64", "both"), default="x86_64")
    ap.add_argument("--write-patches", action="store_true")
    args = ap.parse_args()

    REPAIR_OUT.mkdir(parents=True, exist_ok=True)
    log("=" * 72)
    log("UNIVERSAL VANADIUM - M158 RUNTIME REPAIR BUILD")
    log("=" * 72)

    arches = ["x86_64", "arm64"] if args.arch == "both" else [args.arch]
    for arch in arches:
        build_arch(arch, args.write_patches)

    log("\nrepaired artifacts in " + str(REPAIR_OUT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
