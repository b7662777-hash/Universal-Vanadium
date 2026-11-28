#!/usr/bin/env python3
"""Apply reproducible Minimal Portability Patchset (Levels 1-5) to M158 working trees,
generate unified diffs under 10_BUILDS/universal_m158/patches/, build & align/sign
experiment APKs (ARM64 + x86_64 + UniversalConfig 227/228) using Android SDK debug key,
and verify native libchrome.so bit-for-bit preservation.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(r"r:\Vanadium Port")
ORIG = ROOT / "03_VANADIUM/official_m158/original"
WORK = ROOT / "03_VANADIUM/official_m158/working"
EXP = ROOT / "03_VANADIUM/official_m158/experiments"
PATCH_DIR = ROOT / "10_BUILDS/universal_m158/patches"
FW_DIR = WORK / "fw_a17"
CFG_DEC = ROOT / "04_APK_ANALYSIS/m158_gitlab/config/apktool_out"

APKTOOL = str(ROOT / ".tools/apktool/apktool.bat")
BT = Path(r"C:\Android\Sdk\build-tools\35.0.0")
ZIPALIGN = str(BT / "zipalign.exe")
APKSIGNER = str(BT / "apksigner.bat")
AAPT2 = str(BT / "aapt2.exe")

DEBUG_KEYSTORE = Path(os.environ["USERPROFILE"]) / ".android/debug.keystore"
# Observed SHA-256 of existing host Android Debug cert:
DEBUG_CERT_SHA256 = "8dcbb98fb6d14b576ebfb3c1d29a8c32e49b8dc30ce214fa9b6c1dc86fd388be"


def run(cmd: list[str], cwd: Path | None = None) -> str:
    res = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, errors="replace")
    if res.returncode != 0:
        raise RuntimeError(f"Command failed ({res.returncode}): {' '.join(cmd)}\n{res.stdout}\n{res.stderr}")
    return res.stdout + res.stderr


def replace_once(text: str, old: str, new: str, label: str) -> str:
    cnt = text.count(old)
    if cnt != 1:
        raise AssertionError(f"Expected 1 match for {label}, found {cnt}")
    return text.replace(old, new, 1)


def copy_tree(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    # Robocopy /MT is dramatically faster than shutil.copytree for 4k+ files on Windows
    res = subprocess.run(
        ["robocopy", str(src), str(dst), "/E", "/MT:8", "/NFL", "/NDL", "/NJH", "/NJS"],
        capture_output=True,
        text=True,
    )
    # Robocopy exit codes 0-7 indicate success
    if res.returncode > 7:
        raise RuntimeError(f"robocopy failed ({res.returncode}): {res.stdout}\n{res.stderr}")


def record_patch(base_dir: Path, mod_dir: Path, rel_files: list[str], patch_path: Path) -> None:
    diffs: list[str] = []
    for rel in rel_files:
        bf = base_dir / rel
        mf = mod_dir / rel
        a = bf.read_text(encoding="utf-8").splitlines(keepends=True) if bf.exists() else []
        b = mf.read_text(encoding="utf-8").splitlines(keepends=True) if mf.exists() else []
        d = list(difflib.unified_diff(a, b, fromfile=f"a/{rel}", tofile=f"b/{rel}"))
        if d:
            diffs.extend(d)
    patch_path.parent.mkdir(parents=True, exist_ok=True)
    with patch_path.open("w", encoding="utf-8", newline="\n") as pf:
        pf.writelines(diffs)


def patch_manifest_and_sdk(tree: Path) -> list[str]:
    changed = ["apktool.yml", "AndroidManifest.xml", "smali/jpe.smali", "smali_classes2/org/chromium/content_public/app/ZygotePreload.smali"]

    # 1. apktool.yml minSdkVersion -> 29
    yml_p = tree / "apktool.yml"
    yml = yml_p.read_text(encoding="utf-8")
    yml = replace_once(yml, "  minSdkVersion: 34\n", "  minSdkVersion: 29\n", "apktool minSdkVersion")
    yml_p.write_text(yml, encoding="utf-8", newline="\n")

    # 2. AndroidManifest.xml identity + config query
    man_p = tree / "AndroidManifest.xml"
    man = man_p.read_text(encoding="utf-8")
    man = man.replace("app.vanadium.browser", "app.vanadium.universal")
    man = man.replace("app.vanadium.config", "app.vanadium.universal.config")
    man_p.write_text(man, encoding="utf-8", newline="\n")

    # 3. Diagnostic minSdk log strings in jpe & ZygotePreload
    for rel in ("smali/jpe.smali", "smali_classes2/org/chromium/content_public/app/ZygotePreload.smali"):
        fp = tree / rel
        t = fp.read_text(encoding="utf-8")
        t = replace_once(t, "minSdkVersion=34", "minSdkVersion=29", f"diag {rel}")
        fp.write_text(t, encoding="utf-8", newline="\n")
    return changed


def patch_hybrid_config(tree: Path) -> list[str]:
    changed = ["smali/t63.smali", "smali/jpe.smali", "smali/nrh.smali"]

    # Stage proto_config.pb2 and all 21 ruleset assets from official VanadiumConfig 227 into unknown/
    unk = tree / "unknown"
    unk.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ORIG / "VanadiumConfig.apk") as zcfg:
        for info in zcfg.infolist():
            if info.filename == "proto_config.pb2" or info.filename.startswith("unindexed_ruleset"):
                (unk / info.filename).write_bytes(zcfg.read(info.filename))

    # 1. t63.smali: Replace GrapheneOS cert SHA-256 + add clean verified resolver & version helper
    t63_p = tree / "smali/t63.smali"
    t63 = t63_p.read_text(encoding="utf-8")
    t63 = replace_once(
        t63,
        '"c6adb8b83c6d4c17d292afde56fd488a51d316ff8f2c11c5410223bff8a7dbb3"',
        f'"{DEBUG_CERT_SHA256}"',
        "t63 cert digest",
    )
    helpers = """
.method public static getVerifiedConfigInfo(Landroid/content/Context;)Landroid/content/pm/PackageInfo;
    .locals 7

    invoke-virtual {p0}, Landroid/content/Context;->getPackageManager()Landroid/content/pm/PackageManager;
    move-result-object v0

    const-string v1, "app.vanadium.universal.config"
    const/16 v2, 0x200

    :try_start_ext
    invoke-virtual {v0, v1, v2}, Landroid/content/pm/PackageManager;->getPackageInfo(Ljava/lang/String;I)Landroid/content/pm/PackageInfo;
    move-result-object v2
    :try_end_ext
    .catch Landroid/content/pm/PackageManager$NameNotFoundException; {:try_start_ext .. :try_end_ext} :catch_ext

    goto :goto_check_ext

    :catch_ext
    const/4 v2, 0x0

    :goto_check_ext
    if-eqz v2, :try_own

    sget-object v3, Lt63;->a:[B
    const/4 v4, 0x1
    invoke-virtual {v0, v1, v3, v4}, Landroid/content/pm/PackageManager;->hasSigningCertificate(Ljava/lang/String;[BI)Z
    move-result v3
    if-eqz v3, :try_own

    invoke-virtual {v2}, Landroid/content/pm/PackageInfo;->getLongVersionCode()J
    move-result-wide v3
    const-wide/16 v5, 0xe3
    cmp-long v3, v3, v5
    if-ltz v3, :try_own

    return-object v2

    :try_own
    invoke-virtual {p0}, Landroid/content/Context;->getPackageName()Ljava/lang/String;
    move-result-object v1
    const/4 v2, 0x0

    :try_start_own
    invoke-virtual {v0, v1, v2}, Landroid/content/pm/PackageManager;->getPackageInfo(Ljava/lang/String;I)Landroid/content/pm/PackageInfo;
    move-result-object v2
    :try_end_own
    .catch Landroid/content/pm/PackageManager$NameNotFoundException; {:try_start_own .. :try_end_own} :catch_own

    goto :goto_check_own

    :catch_own
    const/4 v2, 0x0

    :goto_check_own
    if-eqz v2, :ret_null

    sget-object v3, Lt63;->a:[B
    const/4 v4, 0x1
    invoke-virtual {v0, v1, v3, v4}, Landroid/content/pm/PackageManager;->hasSigningCertificate(Ljava/lang/String;[BI)Z
    move-result v3
    if-eqz v3, :ret_null

    return-object v2

    :ret_null
    const/4 v2, 0x0
    return-object v2
.end method

.method public static getEffectiveConfigVersion(Landroid/content/Context;Landroid/content/pm/PackageInfo;)J
    .locals 2

    invoke-virtual {p0}, Landroid/content/Context;->getPackageName()Ljava/lang/String;
    move-result-object v0
    iget-object v1, p1, Landroid/content/pm/PackageInfo;->packageName:Ljava/lang/String;
    invoke-virtual {v0, v1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v0
    if-eqz v0, :ext_ver

    const-wide/16 v0, 0xe3
    return-wide v0

    :ext_ver
    invoke-virtual {p1}, Landroid/content/pm/PackageInfo;->getLongVersionCode()J
    move-result-wide v0
    return-wide v0
.end method
"""
    t63_p.write_text(t63 + helpers, encoding="utf-8", newline="\n")

    # 2. jpe.smali: Replace external app.vanadium.config-only gate with Lt63.getVerifiedConfigInfo
    jpe_p = tree / "smali/jpe.smali"
    jpe = jpe_p.read_text(encoding="utf-8")
    old_jpe = """    const-string v8, "app.vanadium.config"

    .line 153
    .line 154
    sget-object v9, Lt63;->a:[B

    .line 155
    .line 156
    invoke-virtual {v0}, Landroid/content/Context;->getPackageManager()Landroid/content/pm/PackageManager;

    .line 157
    .line 158
    .line 159
    move-result-object v10

    .line 160
    invoke-virtual {v10, v8, v9, v6}, Landroid/content/pm/PackageManager;->hasSigningCertificate(Ljava/lang/String;[BI)Z

    .line 161
    .line 162
    .line 163
    move-result v8"""
    new_jpe = """    invoke-static {v0}, Lt63;->getVerifiedConfigInfo(Landroid/content/Context;)Landroid/content/pm/PackageInfo;

    move-result-object v8"""
    jpe = replace_once(jpe, old_jpe, new_jpe, "jpe config check")
    jpe_p.write_text(jpe, encoding="utf-8", newline="\n")

    # 3. nrh.smali: Resolve verified companion OR verified self-fallback APK + version 227
    nrh_p = tree / "smali/nrh.smali"
    nrh = nrh_p.read_text(encoding="utf-8")
    old_nrh_1 = """    const-string v2, "app.vanadium.config"

    .line 10
    .line 11
    const/16 v3, 0x200

    .line 12
    .line 13
    invoke-static {v3, v1, v2}, Ltrh;->c(ILandroid/content/Context;Ljava/lang/String;)Landroid/content/pm/PackageInfo;

    .line 14
    .line 15
    .line 16
    move-result-object v2

    .line 17
    const/4 v4, 0x1

    .line 18
    const/4 v5, 0x0

    .line 19
    if-nez v2, :cond_0

    .line 20
    .line 21
    const-string v0, "cr_VanadiumConfParser"

    .line 22
    .line 23
    const-string v2, "unverified config package not found"

    .line 24
    .line 25
    new-instance v3, Ljava/lang/IllegalStateException;

    .line 26
    .line 27
    invoke-direct {v3}, Ljava/lang/IllegalStateException;-><init>()V

    .line 28
    .line 29
    .line 30
    invoke-static {v0, v2, v3}, Landroid/util/Log;->e(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I

    .line 31
    .line 32
    .line 33
    goto/16 :goto_d

    .line 34
    .line 35
    :cond_0
    const-string v2, "app.vanadium.config"

    .line 36
    .line 37
    sget-object v6, Lt63;->a:[B

    .line 38
    .line 39
    invoke-virtual {v1}, Landroid/content/Context;->getPackageManager()Landroid/content/pm/PackageManager;

    .line 40
    .line 41
    .line 42
    move-result-object v7

    .line 43
    invoke-virtual {v7, v2, v6, v4}, Landroid/content/pm/PackageManager;->hasSigningCertificate(Ljava/lang/String;[BI)Z

    .line 44
    .line 45
    .line 46
    move-result v2

    .line 47
    if-nez v2, :cond_1

    .line 48
    .line 49
    const-string v0, "cr_VanadiumConfParser"

    .line 50
    .line 51
    const-string v2, "not parsing config with unverified config package"

    .line 52
    .line 53
    invoke-static {v0, v2}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;)I

    .line 54
    .line 55
    .line 56
    sget-object v5, Lrrh;->e:Lrrh;

    .line 57
    .line 58
    goto/16 :goto_d"""
    new_nrh_1 = """    const/4 v4, 0x1

    const/4 v5, 0x0

    invoke-static {v1}, Lt63;->getVerifiedConfigInfo(Landroid/content/Context;)Landroid/content/pm/PackageInfo;

    move-result-object v2

    if-nez v2, :cond_1

    const-string v0, "cr_VanadiumConfParser"

    const-string v2, "not parsing config with unverified config package"

    invoke-static {v0, v2}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;)I

    sget-object v5, Lrrh;->e:Lrrh;

    goto/16 :goto_d"""
    nrh = replace_once(nrh, old_nrh_1, new_nrh_1, "nrh verify gate")

    old_nrh_2 = """    const-string v7, "app.vanadium.config"

    .line 130
    .line 131
    invoke-static {v3, v1, v7}, Ltrh;->c(ILandroid/content/Context;Ljava/lang/String;)Landroid/content/pm/PackageInfo;

    .line 132
    .line 133
    .line 134
    move-result-object v3

    .line 135
    if-nez v3, :cond_5

    .line 136
    .line 137
    const-string v0, "cr_VanadiumConfParser"

    .line 138
    .line 139
    const-string v2, "config package not found"

    .line 140
    .line 141
    new-instance v3, Ljava/lang/IllegalStateException;

    .line 142
    .line 143
    invoke-direct {v3}, Ljava/lang/IllegalStateException;-><init>()V

    .line 144
    .line 145
    .line 146
    invoke-static {v0, v2, v3}, Landroid/util/Log;->e(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I

    .line 147
    .line 148
    .line 149
    sget-object v5, Lrrh;->e:Lrrh;

    .line 150
    .line 151
    goto/16 :goto_d

    .line 152
    .line 153
    :cond_5
    invoke-virtual {v3}, Landroid/content/pm/PackageInfo;->getLongVersionCode()J

    .line 154
    .line 155
    .line 156
    move-result-wide v10"""
    new_nrh_2 = """    invoke-static {v1}, Lt63;->getVerifiedConfigInfo(Landroid/content/Context;)Landroid/content/pm/PackageInfo;

    move-result-object v3

    if-nez v3, :cond_5

    const-string v0, "cr_VanadiumConfParser"

    const-string v2, "config package not found"

    new-instance v3, Ljava/lang/IllegalStateException;

    invoke-direct {v3}, Ljava/lang/IllegalStateException;-><init>()V

    invoke-static {v0, v2, v3}, Landroid/util/Log;->e(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I

    sget-object v5, Lrrh;->e:Lrrh;

    goto/16 :goto_d

    :cond_5
    invoke-static {v1, v3}, Lt63;->getEffectiveConfigVersion(Landroid/content/Context;Landroid/content/pm/PackageInfo;)J

    move-result-wide v10"""
    nrh = replace_once(nrh, old_nrh_2, new_nrh_2, "nrh load & version gate")

    nrh = replace_once(nrh, 'const-string v0, "app.vanadium.config"', 'const-string v0, "app.vanadium.universal.config"', "nrh pkg ctx")
    nrh = replace_once(nrh, "App app.vanadium.config failed", "App app.vanadium.universal.config failed", "nrh log ctx")
    nrh_p.write_text(nrh, encoding="utf-8", newline="\n")
    return changed


def patch_xo3_api31_guard(tree: Path) -> list[str]:
    xo3_p = tree / "smali/xo3.smali"
    xo3 = xo3_p.read_text(encoding="utf-8")
    old = """.method public final a()Ljava/lang/reflect/Member;
    .locals 2

    .line 1"""
    new = """.method public final a()Ljava/lang/reflect/Member;
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x1f

    if-ge v0, v1, :cond_sdk31

    const/4 v0, 0x0

    return-object v0

    :cond_sdk31
    .line 1"""
    xo3 = replace_once(xo3, old, new, "xo3 api31 guard")
    xo3_p.write_text(xo3, encoding="utf-8", newline="\n")
    return ["smali/xo3.smali"]


def patch_permissions_and_bluetooth(tree: Path) -> list[str]:
    changed = [
        "smali_classes2/org/chromium/components/permissions/PermissionUtil.smali",
        "smali_classes2/org/chromium/device/bluetooth/ChromeBluetoothAdapter.smali",
    ]

    # 1. PermissionUtil.smali
    pu_p = tree / changed[0]
    pu = pu_p.read_text(encoding="utf-8")

    # 1a. M158 LNA regression fix: case 109/110 (:cond_3) guard SDK_INT >= 37
    old_lna = """    :cond_3
    sget-object p0, Lorg/chromium/components/permissions/PermissionUtil;->g:[Ljava/lang/String;"""
    new_lna = """    :cond_3
    sget p0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v0, 0x25

    if-lt p0, v0, :cond_lna_legacy

    return-object v5

    :cond_lna_legacy
    sget-object p0, Lorg/chromium/components/permissions/PermissionUtil;->g:[Ljava/lang/String;"""
    # Wait: if SDK_INT >= 37 (:cond_lna_use) vs < 37 -> return empty! Fix branch condition carefully:
    new_lna = """    :cond_3
    sget p0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v0, 0x25

    if-ge p0, v0, :cond_lna_ok

    return-object v5

    :cond_lna_ok
    sget-object p0, Lorg/chromium/components/permissions/PermissionUtil;->g:[Ljava/lang/String;"""
    pu = replace_once(pu, old_lna, new_lna, "PermissionUtil LNA SDK<37")

    # 1b. Notifications API < 33 guard at :cond_b (v5 is NOT initialized yet at :cond_b, use PermissionUtil;->i directly!)
    old_notif = """    :cond_b
    sget-object p0, Lorg/chromium/components/permissions/PermissionUtil;->e:[Ljava/lang/String;"""
    new_notif = """    :cond_b
    sget p0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v0, 0x21

    if-ge p0, v0, :cond_notif_ok

    sget-object p0, Lorg/chromium/components/permissions/PermissionUtil;->i:[Ljava/lang/String;

    return-object p0

    :cond_notif_ok
    sget-object p0, Lorg/chromium/components/permissions/PermissionUtil;->e:[Ljava/lang/String;"""
    pu = replace_once(pu, old_notif, new_notif, "PermissionUtil NOTIF SDK<33")

    # 1c. Bluetooth Android 10-11 (< 31) permission helpers
    old_bt_loc = """.method public static needsLocationPermissionForBluetooth(Lorg/chromium/ui/base/WindowAndroid;)Z
    .locals 0

    .line 1
    const/4 p0, 0x0

    .line 2
    return p0
.end method"""
    new_bt_loc = """.method public static needsLocationPermissionForBluetooth(Lorg/chromium/ui/base/WindowAndroid;)Z
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x1f

    if-ge v0, v1, :cond_bt_loc_ok

    const-string v0, "android.permission.ACCESS_FINE_LOCATION"

    invoke-virtual {p0, v0}, Lorg/chromium/ui/base/WindowAndroid;->hasPermission(Ljava/lang/String;)Z

    move-result v0

    xor-int/lit8 v0, v0, 0x1

    return v0

    :cond_bt_loc_ok
    const/4 p0, 0x0

    return p0
.end method"""
    pu = replace_once(pu, old_bt_loc, new_bt_loc, "needsLocationPermissionForBluetooth")

    old_bt_near = """.method public static needsNearbyDevicesPermissionForBluetooth(Lorg/chromium/ui/base/WindowAndroid;)Z
    .locals 1

    .line 1
    const-string v0, "android.permission.BLUETOOTH_SCAN" """
    # Notice trailing space might not exist on line 1030, match cleanly without trailing space:
    old_bt_near = """.method public static needsNearbyDevicesPermissionForBluetooth(Lorg/chromium/ui/base/WindowAndroid;)Z
    .locals 1

    .line 1
    const-string v0, "android.permission.BLUETOOTH_SCAN\""""
    new_bt_near = """.method public static needsNearbyDevicesPermissionForBluetooth(Lorg/chromium/ui/base/WindowAndroid;)Z
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x1f

    if-ge v0, v1, :cond_near_ok

    const/4 v0, 0x0

    return v0

    :cond_near_ok
    const-string v0, "android.permission.BLUETOOTH_SCAN\""""
    pu = replace_once(pu, old_bt_near, new_bt_near, "needsNearbyDevicesPermissionForBluetooth")

    pu_p.write_text(pu, encoding="utf-8", newline="\n")

    # 2. ChromeBluetoothAdapter.smali: Android 10-11 (< 31) fallback to ACCESS_FINE_LOCATION
    cba_p = tree / changed[1]
    cba = cba_p.read_text(encoding="utf-8")
    old_get_os = """.method public final getOsPermissionStatus()I
    .locals 2

    .line 1
    invoke-virtual {p0}, Lorg/chromium/device/bluetooth/ChromeBluetoothAdapter;->isPresent()Z

    .line 2
    .line 3
    .line 4
    move-result v0

    .line 5
    const/4 v1, 0x1

    .line 6
    if-eqz v0, :cond_0

    .line 7
    .line 8
    iget-object p0, p0, Lorg/chromium/device/bluetooth/ChromeBluetoothAdapter;->b:Lorg/chromium/device/bluetooth/wrapper/BluetoothAdapterWrapper;

    .line 9
    .line 10
    iget-object p0, p0, Lorg/chromium/device/bluetooth/wrapper/BluetoothAdapterWrapper;->b:Landroid/content/Context;

    .line 11
    .line 12
    const-string v0, "android.permission.BLUETOOTH_SCAN\""""
    new_get_os = """.method public final getOsPermissionStatus()I
    .locals 2

    .line 1
    invoke-virtual {p0}, Lorg/chromium/device/bluetooth/ChromeBluetoothAdapter;->isPresent()Z

    .line 2
    .line 3
    .line 4
    move-result v0

    .line 5
    const/4 v1, 0x1

    .line 6
    if-eqz v0, :cond_0

    .line 7
    .line 8
    iget-object p0, p0, Lorg/chromium/device/bluetooth/ChromeBluetoothAdapter;->b:Lorg/chromium/device/bluetooth/wrapper/BluetoothAdapterWrapper;

    .line 9
    .line 10
    iget-object p0, p0, Lorg/chromium/device/bluetooth/wrapper/BluetoothAdapterWrapper;->b:Landroid/content/Context;

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x1f

    if-ge v0, v1, :cond_bt_os_31

    const-string v0, "android.permission.ACCESS_FINE_LOCATION"

    invoke-virtual {p0, v0}, Landroid/content/Context;->checkCallingOrSelfPermission(Ljava/lang/String;)I

    move-result p0

    if-nez p0, :cond_bt_no

    const/4 v1, 0x2

    return v1

    :cond_bt_no
    const/4 v1, 0x1

    return v1

    :cond_bt_os_31
    const/4 v1, 0x1

    const-string v0, "android.permission.BLUETOOTH_SCAN\""""
    cba = replace_once(cba, old_get_os, new_get_os, "ChromeBluetoothAdapter.getOsPermissionStatus")

    old_start_scan = """    iget-object v0, v0, Lorg/chromium/device/bluetooth/wrapper/BluetoothAdapterWrapper;->b:Landroid/content/Context;

    .line 11
    .line 12
    const-string v2, "android.permission.BLUETOOTH_SCAN\""""
    new_start_scan = """    iget-object v0, v0, Lorg/chromium/device/bluetooth/wrapper/BluetoothAdapterWrapper;->b:Landroid/content/Context;

    sget v2, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v3, 0x1f

    if-ge v2, v3, :cond_bt_scan_31

    const-string v2, "android.permission.ACCESS_FINE_LOCATION"

    invoke-virtual {v0, v2}, Landroid/content/Context;->checkCallingOrSelfPermission(Ljava/lang/String;)I

    move-result v0

    if-nez v0, :cond_1

    goto :goto_scan_ok

    :cond_bt_scan_31
    const-string v2, "android.permission.BLUETOOTH_SCAN\""""
    cba = replace_once(cba, old_start_scan, new_start_scan, "ChromeBluetoothAdapter.startScan prefix")
    old_start_scan_ok = """    if-nez v0, :cond_1

    .line 27
    .line 28
    iget-object p0, p0, Lorg/chromium/device/bluetooth/ChromeBluetoothAdapter;->c:Lfh2;"""
    new_start_scan_ok = """    if-nez v0, :cond_1

    :goto_scan_ok
    iget-object p0, p0, Lorg/chromium/device/bluetooth/ChromeBluetoothAdapter;->c:Lfh2;"""
    cba = replace_once(cba, old_start_scan_ok, new_start_scan_ok, "ChromeBluetoothAdapter.startScan target")

    old_paired = """    if-eqz v1, :cond_4

    .line 14
    .line 15
    const-string v1, "android.permission.BLUETOOTH_CONNECT\""""
    new_paired = """    if-eqz v1, :cond_4

    sget v1, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v3, 0x1f

    if-lt v1, v3, :cond_paired_ok

    const-string v1, "android.permission.BLUETOOTH_CONNECT\""""
    cba = replace_once(cba, old_paired, new_paired, "ChromeBluetoothAdapter.populatePairedDevices check")
    old_paired_ok = """    if-nez v1, :cond_4

    .line 22
    .line 23
    iget-object v0, v0, Lorg/chromium/device/bluetooth/wrapper/BluetoothAdapterWrapper;->a:Landroid/bluetooth/BluetoothAdapter;"""
    new_paired_ok = """    if-nez v1, :cond_4

    :cond_paired_ok
    iget-object v0, v0, Lorg/chromium/device/bluetooth/wrapper/BluetoothAdapterWrapper;->a:Landroid/bluetooth/BluetoothAdapter;"""
    cba = replace_once(cba, old_paired_ok, new_paired_ok, "ChromeBluetoothAdapter.populatePairedDevices target")

    cba_p.write_text(cba, encoding="utf-8", newline="\n")
    return changed


def patch_notif_controller(tree: Path) -> list[str]:
    p2a_p = tree / "smali/p2a.smali"
    p2a = p2a_p.read_text(encoding="utf-8")
    old = """.method public final a()Z
    .locals 18

    .line 1
    move-object/from16 v0, p0"""
    new = """.method public final a()Z
    .locals 18

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x21

    if-ge v0, v1, :cond_notif_ctrl_33

    const/4 v0, 0x0

    return v0

    :cond_notif_ctrl_33
    .line 1
    move-object/from16 v0, p0"""
    p2a = replace_once(p2a, old, new, "p2a.a SDK<33 guard")
    p2a_p.write_text(p2a, encoding="utf-8", newline="\n")
    return ["smali/p2a.smali"]


def build_and_sign(dec_dir: Path, raw_apk: Path, aligned_apk: Path, signed_apk: Path) -> None:
    EXP.mkdir(parents=True, exist_ok=True)
    run([APKTOOL, "b", "-f", "-p", str(FW_DIR), "-o", str(raw_apk), str(dec_dir)])
    # Page align 16 KiB (.so stored alignment on Android 15+) cleanly
    try:
        run([ZIPALIGN, "-P", "16", "-f", "4", str(raw_apk), str(aligned_apk)])
    except Exception:
        run([ZIPALIGN, "-p", "-f", "4", str(raw_apk), str(aligned_apk)])
    if signed_apk.exists():
        signed_apk.unlink()
    run(
        [
            APKSIGNER,
            "sign",
            "--ks",
            str(DEBUG_KEYSTORE),
            "--ks-pass",
            "pass:android",
            "--key-pass",
            "pass:android",
            "--min-sdk-version",
            "29",
            "--v1-signing-enabled",
            "false",
            "--v2-signing-enabled",
            "true",
            "--v3-signing-enabled",
            "true",
            "--out",
            str(signed_apk),
            str(aligned_apk),
        ]
    )


def build_universal_config(version_code: int, out_apk: Path) -> None:
    tmp_cfg = WORK / f"_cfg_{version_code}_tmp"
    copy_tree(CFG_DEC, tmp_cfg)
    yml_p = tmp_cfg / "apktool.yml"
    yml = yml_p.read_text(encoding="utf-8")
    yml = replace_once(yml, "  minSdkVersion: 34\n", "  minSdkVersion: 29\n", "cfg minSdk")
    yml = replace_once(yml, "  versionCode: 227\n", f"  versionCode: {version_code}\n", "cfg versionCode")
    yml = replace_once(yml, "  versionName: 227\n", f"  versionName: {version_code}\n", "cfg versionName")
    yml_p.write_text(yml, encoding="utf-8", newline="\n")

    man_p = tmp_cfg / "AndroidManifest.xml"
    man = man_p.read_text(encoding="utf-8").replace("app.vanadium.config", "app.vanadium.universal.config")
    man_p.write_text(man, encoding="utf-8", newline="\n")

    raw_apk = WORK / f"_cfg_{version_code}_unsigned.apk"
    aligned_apk = WORK / f"_cfg_{version_code}_aligned.apk"
    build_and_sign(tmp_cfg, raw_apk, aligned_apk, out_apk)
    shutil.rmtree(tmp_cfg, ignore_errors=True)
    raw_apk.unlink(missing_ok=True)
    aligned_apk.unlink(missing_ok=True)


def apply_all_patches_with_diffs(base_dec: Path, mod_dec: Path, write_patches: bool) -> None:
    copy_tree(base_dec, mod_dec)

    # Generate step-by-step unified patch files cleanly
    staged_prev = base_dec

    f1 = patch_manifest_and_sdk(mod_dec)
    if write_patches:
        record_patch(base_dec, mod_dec, f1, PATCH_DIR / "01_manifest_min29_and_identity.patch")

    tmp_snap = WORK / "_snap_step1"
    if write_patches:
        copy_tree(mod_dec, tmp_snap)
    f2 = patch_hybrid_config(mod_dec)
    if write_patches:
        record_patch(tmp_snap, mod_dec, f2, PATCH_DIR / "02_hybrid_config_fallback_and_cert_pin.patch")
        copy_tree(mod_dec, tmp_snap)

    f3 = patch_xo3_api31_guard(mod_dec)
    if write_patches:
        record_patch(tmp_snap, mod_dec, f3, PATCH_DIR / "03_custom_os_api31_location_guard.patch")
        copy_tree(mod_dec, tmp_snap)

    f4 = patch_permissions_and_bluetooth(mod_dec)
    if write_patches:
        record_patch(tmp_snap, mod_dec, f4, PATCH_DIR / "04_permission_util_lna_notif_bluetooth_guards.patch")
        copy_tree(mod_dec, tmp_snap)

    f5 = patch_notif_controller(mod_dec)
    if write_patches:
        record_patch(tmp_snap, mod_dec, f5, PATCH_DIR / "05_notification_controller_sdk33_guard.patch")
        shutil.rmtree(tmp_snap, ignore_errors=True)


def sha256_zip_entry(apk_path: Path, entry: str) -> str:
    with zipfile.ZipFile(apk_path) as z:
        return hashlib.sha256(z.read(entry)).hexdigest()


def main() -> int:
    PATCH_DIR.mkdir(parents=True, exist_ok=True)
    EXP.mkdir(parents=True, exist_ok=True)

    # 1. Build ARM64 Universal Vanadium M158 experiment APK + export 5 patches from clean GitLab base
    arm64_mod = WORK / "browser_arm64_patched"
    apply_all_patches_with_diffs(WORK / "browser_decoded", arm64_mod, write_patches=True)
    arm64_exp = EXP / "UniversalVanadium-m158-arm64-exp.apk"
    arm64_uns = WORK / "_arm64_unsigned.apk"
    arm64_aln = WORK / "_arm64_aligned.apk"
    build_and_sign(arm64_mod, arm64_uns, arm64_aln, arm64_exp)
    arm64_uns.unlink(missing_ok=True)
    arm64_aln.unlink(missing_ok=True)
    print("BUILT ARM64:", arm64_exp, arm64_exp.stat().st_size, "B")

    # Verify native libchrome.so bit-for-bit identical inside ARM64 experiment
    orig_so_sha = sha256_zip_entry(ORIG / "VanadiumBrowser.apk", "lib/arm64-v8a/libchrome.so")
    exp_so_sha = sha256_zip_entry(arm64_exp, "lib/arm64-v8a/libchrome.so")
    assert orig_so_sha == exp_so_sha, f"libchrome.so mismatch! {orig_so_sha} != {exp_so_sha}"
    print("VERIFIED libchrome.so IDENTICAL:", exp_so_sha)

    # 2. Build x86_64 Universal Vanadium M158 experiment APK cleanly (same 5 patches) for live AVD run
    x64_mod = WORK / "browser_x86_64_patched"
    apply_all_patches_with_diffs(WORK / "browser_x86_64_decoded", x64_mod, write_patches=False)
    x64_exp = EXP / "UniversalVanadium-m158-x86_64-exp.apk"
    x64_uns = WORK / "_x64_unsigned.apk"
    x64_aln = WORK / "_x64_aligned.apk"
    build_and_sign(x64_mod, x64_uns, x64_aln, x64_exp)
    x64_uns.unlink(missing_ok=True)
    x64_aln.unlink(missing_ok=True)
    print("BUILT X86_64:", x64_exp, x64_exp.stat().st_size, "B")

    # 3. Build UniversalConfig 227 and 228 (for out-of-band upgrade test)
    cfg227 = EXP / "UniversalVanadiumConfig-227-exp.apk"
    cfg228 = EXP / "UniversalVanadiumConfig-228-upgrade-exp.apk"
    build_universal_config(227, cfg227)
    build_universal_config(228, cfg228)
    print("BUILT CONFIG 227 & 228:", cfg227.stat().st_size, cfg228.stat().st_size)

    # 4. Verify all built APKs cleanly
    summary = {}
    for p in (arm64_exp, x64_exp, cfg227, cfg228):
        sig_out = run([APKSIGNER, "verify", "--verbose", "--print-certs", str(p)])
        badg = run([AAPT2, "dump", "badging", str(p)])
        first_line = badg.splitlines()[0] if badg else ""
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        summary[p.name] = {
            "bytes": p.stat().st_size,
            "sha256": h,
            "badging": first_line,
            "v2": "v2 scheme (APK Signature Scheme v2): true" in sig_out,
            "v3": "v3 scheme (APK Signature Scheme v3): true" in sig_out,
            "v1": "v1 scheme (JAR signing): false" in sig_out,
        }
        print(f"VERIFIED {p.name}: v2={summary[p.name]['v2']} v3={summary[p.name]['v3']} v1_off={summary[p.name]['v1']} | {first_line}")
    (EXP / "experiment_build_manifest.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
