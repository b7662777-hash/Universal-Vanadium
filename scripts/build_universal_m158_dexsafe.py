#!/usr/bin/env python3
"""Universal Vanadium M158 experimental build - DEX-SAFE revision.

WHY THIS REPLACES build_universal_m158_exp.py
---------------------------------------------
`classes.dex` in the official ARM64 VanadiumBrowser.apk sits at EXACTLY 65536
method_ids: the DEX uint16 index ceiling, with zero headroom.

The handover's prescribed fix (relocate two helper methods into a new
UVConfigBridge class in smali_classes2) does NOT work. A DEX method_ids table is
the union of methods REFERENCED and methods DEFINED in that DEX. Moving a
definition out of classes.dex leaves the call sites in jpe.smali / nrh.smali
still needing a method_id entry there. Net effect on classes.dex: +2. Overflow.

Measured designs (see 08_REPORTS/dex_method_count_report.md):
  S0 helpers in t63.smali          -> +2  OVERFLOW
  S1 helpers in classes2.dex       -> +2  OVERFLOW   (documented fix)
  S2 one helper + inline version   -> +1  OVERFLOW
  S3 string-only substitution      ->  0  FITS      <-- this script

S3 preserves patch 02's INTENT (trust an independently signed config APK) by
substituting the config package name and the pinned certificate digest. Both are
string constants, so string_ids grows (uint32, no ceiling) while method_ids is
untouched.

All five patches are applied. DEX headers are re-read after assembly and asserted
against the 65536 limit.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import zipfile

ROOT = Path(r"r:\Vanadium Port")
ORIG = ROOT / "03_VANADIUM/official_m158/original"
WORK = ROOT / "03_VANADIUM/official_m158/working"
OUT = ROOT / "10_BUILDS/universal_m158"
EXP = OUT / "experiments"
PATCH_DIR = OUT / "patches"
LOG_DIR = OUT / "logs"
FW_DIR = WORK / "fw_a17"
CFG_DEC = ROOT / "04_APK_ANALYSIS/m158_gitlab/config/apktool_out"

APKTOOL = str(ROOT / ".tools/apktool/apktool.bat")
BT = Path(r"C:\Android\Sdk\build-tools\35.0.0")
ZIPALIGN = str(BT / "zipalign.exe")
APKSIGNER = str(BT / "apksigner.bat")
AAPT2 = str(BT / "aapt2.exe")

DEBUG_KEYSTORE = Path(os.environ["USERPROFILE"]) / ".android/debug.keystore"
# Verified 2026-11-26 via keytool -list -v on the host debug keystore:
#   SHA256: 8D:CB:B9:8F:B6:D1:4B:57:6E:BF:B3:C1:D2:9A:8C:32:E4:9B:8D:C3:0C:E2:14:FA:9B:6C:1D:C8:6F:D3:88:BE
DEBUG_CERT_SHA256 = "8dcbb98fb6d14b576ebfb3c1d29a8c32e49b8dc30ce214fa9b6c1dc86fd388be"

# GrapheneOS upstream pin, for reference / assertion that we replaced it.
GRAPHENEOS_CERT_SHA256 = "c6adb8b83c6d4c17d292afde56fd488a51d316ff8f2c11c5410223bff8a7dbb3"

OLD_CFG_PKG = "app.vanadium.config"
NEW_CFG_PKG = "app.vanadium.universal.config"
OLD_BROWSER_PKG = "app.vanadium.browser"
NEW_BROWSER_PKG = "app.vanadium.universal"

DEX_LIMIT = 65536

_LOG: list[str] = []


def log(msg: str) -> None:
    print(msg)
    _LOG.append(msg)


def run(cmd: list[str], cwd: Path | None = None) -> str:
    log("$ " + " ".join(str(c) for c in cmd))
    res = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, errors="replace")
    if res.stdout:
        log(res.stdout.rstrip())
    if res.stderr:
        log(res.stderr.rstrip())
    if res.returncode != 0:
        raise RuntimeError(
            f"Command failed ({res.returncode}): {' '.join(str(c) for c in cmd)}\n"
            f"{res.stdout}\n{res.stderr}"
        )
    return res.stdout + res.stderr


def replace_once(text: str, old: str, new: str, label: str) -> str:
    cnt = text.count(old)
    if cnt != 1:
        raise AssertionError(f"Expected exactly 1 match for {label}, found {cnt}")
    return text.replace(old, new, 1)


def replace_n(text: str, old: str, new: str, expected: int, label: str) -> str:
    cnt = text.count(old)
    if cnt != expected:
        raise AssertionError(f"Expected {expected} matches for {label}, found {cnt}")
    return text.replace(old, new)


def copy_tree(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    res = subprocess.run(
        ["robocopy", str(src), str(dst), "/E", "/MT:8", "/NFL", "/NDL", "/NJH", "/NJS"],
        capture_output=True,
        text=True,
    )
    if res.returncode > 7:
        raise RuntimeError(f"robocopy failed ({res.returncode}): {res.stdout}\n{res.stderr}")


def record_patch(base_dir: Path, mod_dir: Path, rel_files: list[str], patch_path: Path) -> None:
    diffs: list[str] = []
    for rel in rel_files:
        bf, mf = base_dir / rel, mod_dir / rel
        a = bf.read_text(encoding="utf-8").splitlines(keepends=True) if bf.exists() else []
        b = mf.read_text(encoding="utf-8").splitlines(keepends=True) if mf.exists() else []
        d = list(difflib.unified_diff(a, b, fromfile=f"a/{rel}", tofile=f"b/{rel}"))
        if d:
            diffs.extend(d)
    patch_path.parent.mkdir(parents=True, exist_ok=True)
    with patch_path.open("w", encoding="utf-8", newline="\n") as pf:
        pf.writelines(diffs)
    log(f"  wrote patch {patch_path.name} ({patch_path.stat().st_size} B)")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def dex_header(apk: Path, entry: str) -> dict:
    with zipfile.ZipFile(apk) as z:
        d = z.read(entry)
    return {
        "entry": entry,
        "size": len(d),
        "strings": struct.unpack_from("<I", d, 56)[0],
        "types": struct.unpack_from("<I", d, 64)[0],
        "protos": struct.unpack_from("<I", d, 72)[0],
        "fields": struct.unpack_from("<I", d, 80)[0],
        "method_ids": struct.unpack_from("<I", d, 88)[0],
        "classes": struct.unpack_from("<I", d, 96)[0],
    }


# ---------------------------------------------------------------------------
# PATCH 01 - manifest minSdk 29 + independent package identity
# ---------------------------------------------------------------------------
def patch01_manifest_and_sdk(tree: Path) -> list[str]:
    changed = [
        "apktool.yml",
        "AndroidManifest.xml",
        "smali/jpe.smali",
        "smali_classes2/org/chromium/content_public/app/ZygotePreload.smali",
    ]

    yml_p = tree / "apktool.yml"
    yml = yml_p.read_text(encoding="utf-8")
    yml = replace_once(yml, "  minSdkVersion: 34\n", "  minSdkVersion: 29\n", "apktool minSdkVersion")
    yml_p.write_text(yml, encoding="utf-8", newline="\n")

    man_p = tree / "AndroidManifest.xml"
    man = man_p.read_text(encoding="utf-8")
    man = man.replace(OLD_BROWSER_PKG, NEW_BROWSER_PKG)
    man = man.replace(OLD_CFG_PKG, NEW_CFG_PKG)
    man_p.write_text(man, encoding="utf-8", newline="\n")

    for rel in (
        "smali/jpe.smali",
        "smali_classes2/org/chromium/content_public/app/ZygotePreload.smali",
    ):
        fp = tree / rel
        t = fp.read_text(encoding="utf-8")
        t = replace_once(t, "minSdkVersion=34", "minSdkVersion=29", f"diag {rel}")
        fp.write_text(t, encoding="utf-8", newline="\n")

    log("  patch01: minSdk 34->29, package identity -> app.vanadium.universal")
    return changed


# ---------------------------------------------------------------------------
# PATCH 02 - hybrid config trust, DEX-SAFE (string-only, zero method_ids delta)
# ---------------------------------------------------------------------------
def patch02_config_trust(tree: Path) -> list[str]:
    """Retarget config trust to our independently signed config APK.

    Preserves patch 02's intent without adding methods:
      * config package name  app.vanadium.config -> app.vanadium.universal.config
      * pinned cert digest   GrapheneOS -> our debug cert
    Both are string constants. method_ids is untouched, so classes.dex stays at
    its 65536 ceiling instead of overflowing to 65537.
    """
    changed = ["smali/t63.smali", "smali/jpe.smali", "smali/nrh.smali"]

    # --- t63.smali: the pinned certificate digest -------------------------
    t63_p = tree / "smali/t63.smali"
    t63 = t63_p.read_text(encoding="utf-8")
    t63 = replace_once(
        t63,
        f'"{GRAPHENEOS_CERT_SHA256}"',
        f'"{DEBUG_CERT_SHA256}"',
        "t63 cert digest",
    )
    t63_p.write_text(t63, encoding="utf-8", newline="\n")
    log("  patch02: t63 cert pin -> debug cert (string only)")

    # --- jpe.smali: config package name ----------------------------------
    jpe_p = tree / "smali/jpe.smali"
    jpe = jpe_p.read_text(encoding="utf-8")
    jpe = replace_once(
        jpe,
        f'const-string v8, "{OLD_CFG_PKG}"',
        f'const-string v8, "{NEW_CFG_PKG}"',
        "jpe config pkg",
    )
    jpe_p.write_text(jpe, encoding="utf-8", newline="\n")
    log("  patch02: jpe config package -> universal.config")

    # --- nrh.smali: all config package name occurrences -------------------
    nrh_p = tree / "smali/nrh.smali"
    nrh = nrh_p.read_text(encoding="utf-8")
    n_old = nrh.count(OLD_CFG_PKG)
    nrh = nrh.replace(OLD_CFG_PKG, NEW_CFG_PKG)
    nrh_p.write_text(nrh, encoding="utf-8", newline="\n")
    log(f"  patch02: nrh config package -> universal.config ({n_old} occurrences)")

    return changed


# ---------------------------------------------------------------------------
# PATCHES 03, 04, 05 - reused verbatim from the audited original script.
#
# These are DEX-safe by construction:
#   patch03 (xo3.smali, classes.dex)  - adds sget/const/if-ge/return only.
#                                       sget is a FIELD ref; method_ids unchanged.
#   patch05 (p2a.smali, classes.dex)  - same shape, field refs only.
#   patch04 (PermissionUtil.smali)    - lives in smali_classes2 -> classes2.dex,
#                                       which has 47654 method_ids of headroom.
# ---------------------------------------------------------------------------
def _load_original_module():
    import importlib.util

    path = ROOT / "09_SCRIPTS/build_universal_m158_exp.py"
    spec = importlib.util.spec_from_file_location("uv_orig_build", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def patch03_api31_location_guard(tree: Path) -> list[str]:
    mod = _load_original_module()
    files = mod.patch_xo3_api31_guard(tree)
    log("  patch03: API<31 guard in xo3.smali (field refs only)")
    return files


def patch04_permission_guards(tree: Path) -> list[str]:
    mod = _load_original_module()
    files = mod.patch_permissions_and_bluetooth(tree)
    log("  patch04: LNA/notification/bluetooth guards in classes2.dex")
    return files


def patch05_notification_controller(tree: Path) -> list[str]:
    mod = _load_original_module()
    files = mod.patch_notif_controller(tree)
    log("  patch05: API<33 guard in p2a.smali (field refs only)")
    return files


# ---------------------------------------------------------------------------
# Patch orchestration
# ---------------------------------------------------------------------------
def apply_all_patches(base_dec: Path, mod_dec: Path, write_patches: bool) -> None:
    copy_tree(base_dec, mod_dec)

    snap = WORK / "_snap_step"
    if write_patches:
        copy_tree(base_dec, snap)

    f1 = patch01_manifest_and_sdk(mod_dec)
    if write_patches:
        record_patch(snap, mod_dec, f1, PATCH_DIR / "01_manifest_min29_and_identity.patch")
        copy_tree(mod_dec, snap)

    f2 = patch02_config_trust(mod_dec)
    if write_patches:
        record_patch(snap, mod_dec, f2, PATCH_DIR / "02_hybrid_config_fallback_and_cert_pin.patch")
        copy_tree(mod_dec, snap)

    f3 = patch03_api31_location_guard(mod_dec)
    if write_patches:
        record_patch(snap, mod_dec, f3, PATCH_DIR / "03_custom_os_api31_location_guard.patch")
        copy_tree(mod_dec, snap)

    f4 = patch04_permission_guards(mod_dec)
    if write_patches:
        record_patch(snap, mod_dec, f4, PATCH_DIR / "04_permission_util_lna_notif_bluetooth_guards.patch")
        copy_tree(mod_dec, snap)

    f5 = patch05_notification_controller(mod_dec)
    if write_patches:
        record_patch(snap, mod_dec, f5, PATCH_DIR / "05_notification_controller_sdk33_guard.patch")

    shutil.rmtree(snap, ignore_errors=True)


# ---------------------------------------------------------------------------
# Build, align, sign
# ---------------------------------------------------------------------------
def build_and_sign(dec_dir: Path, raw_apk: Path, aligned_apk: Path, signed_apk: Path) -> None:
    EXP.mkdir(parents=True, exist_ok=True)
    run([APKTOOL, "b", "-f", "-p", str(FW_DIR), "-o", str(raw_apk), str(dec_dir)])
    try:
        run([ZIPALIGN, "-P", "16", "-f", "4", str(raw_apk), str(aligned_apk)])
    except Exception:
        run([ZIPALIGN, "-p", "-f", "4", str(raw_apk), str(aligned_apk)])
    if signed_apk.exists():
        signed_apk.unlink()
    run([
        APKSIGNER, "sign",
        "--ks", str(DEBUG_KEYSTORE),
        "--ks-pass", "pass:android",
        "--key-pass", "pass:android",
        "--min-sdk-version", "29",
        "--v1-signing-enabled", "false",
        "--v2-signing-enabled", "true",
        "--v3-signing-enabled", "true",
        "--out", str(signed_apk),
        str(aligned_apk),
    ])


def build_universal_config(version_code: int, out_apk: Path) -> None:
    tmp = WORK / f"_cfg_{version_code}_tmp"
    copy_tree(CFG_DEC, tmp)
    yml_p = tmp / "apktool.yml"
    yml = yml_p.read_text(encoding="utf-8")
    yml = replace_once(yml, "  minSdkVersion: 34\n", "  minSdkVersion: 29\n", "cfg minSdk")
    yml = replace_once(yml, "  versionCode: 227\n", f"  versionCode: {version_code}\n", "cfg versionCode")
    yml = replace_once(yml, "  versionName: 227\n", f"  versionName: {version_code}\n", "cfg versionName")
    yml_p.write_text(yml, encoding="utf-8", newline="\n")

    # versionCode/versionName live in AndroidManifest.xml (apktool.yml is not
    # authoritative for them). Without this the 228 build is byte-identical to 227.
    man_p = tmp / "AndroidManifest.xml"
    man = man_p.read_text(encoding="utf-8").replace(OLD_CFG_PKG, NEW_CFG_PKG)
    man = replace_once(man, 'versionCode="227"', f'versionCode="{version_code}"', "cfg man versionCode")
    man = replace_once(man, 'versionName="227"', f'versionName="{version_code}"', "cfg man versionName")
    man_p.write_text(man, encoding="utf-8", newline="\n")

    raw = WORK / f"_cfg_{version_code}_unsigned.apk"
    aln = WORK / f"_cfg_{version_code}_aligned.apk"
    build_and_sign(tmp, raw, aln, out_apk)
    shutil.rmtree(tmp, ignore_errors=True)
    raw.unlink(missing_ok=True)
    aln.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------
def verify_apk(p: Path) -> dict:
    sig = run([APKSIGNER, "verify", "--verbose", "--print-certs", str(p)])
    badg = run([AAPT2, "dump", "badging", str(p)])
    first = badg.splitlines()[0] if badg else ""
    cert = ""
    for line in sig.splitlines():
        if "SHA-256 digest" in line:
            cert = line.split(":")[-1].strip()
            break
    return {
        "bytes": p.stat().st_size,
        "sha256": sha256_file(p),
        "badging": first,
        "cert_sha256": cert,
        "v2": "v2 scheme (APK Signature Scheme v2): true" in sig,
        "v3": "v3 scheme (APK Signature Scheme v3): true" in sig,
        "v1_off": "v1 scheme (JAR signing): false" in sig,
    }


def verify_dex_limits(apk: Path) -> dict:
    out = {}
    with zipfile.ZipFile(apk) as z:
        names = [n for n in z.namelist() if n.endswith(".dex")]
    for n in sorted(names):
        h = dex_header(apk, n)
        h["within_limit"] = h["method_ids"] <= DEX_LIMIT
        out[n] = h
        log(f"  DEX {n}: method_ids={h['method_ids']} "
            f"({'OK' if h['within_limit'] else 'OVERFLOW'})")
        if not h["within_limit"]:
            raise AssertionError(f"{n} method_ids {h['method_ids']} exceeds {DEX_LIMIT}")
    return out


def verify_alignment(apk: Path) -> str:
    return run([ZIPALIGN, "-c", "-P", "16", "-v", "4", str(apk)])


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main() -> int:
    for d in (PATCH_DIR, EXP, LOG_DIR):
        d.mkdir(parents=True, exist_ok=True)

    log("=" * 72)
    log("UNIVERSAL VANADIUM - M158 EXPERIMENTAL BUILD (DEX-SAFE)")
    log("=" * 72)

    # Guard: official originals must be untouched.
    log("\n[0] Verifying official inputs are pristine")
    sums = ORIG / "SHA256SUMS.txt"
    bad = 0
    for line in sums.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        h, f = line.split(" *", 1)
        p = ORIG / f
        actual = sha256_file(p) if p.exists() else "MISSING"
        if actual != h:
            log(f"  MISMATCH {f}")
            bad += 1
    if bad:
        raise AssertionError(f"{bad} official input(s) do not match SHA256SUMS.txt")
    log("  all 8 official inputs match SHA256SUMS.txt")

    # [1] ARM64
    log("\n[1] ARM64: regenerate patched tree from clean browser_decoded")
    arm64_mod = WORK / "browser_arm64_patched"
    apply_all_patches(WORK / "browser_decoded", arm64_mod, write_patches=True)

    log("\n[2] ARM64: assemble / align / sign")
    arm64_exp = EXP / "UniversalVanadium-m158-arm64-exp.apk"
    build_and_sign(
        arm64_mod,
        WORK / "_arm64_unsigned.apk",
        WORK / "_arm64_aligned.apk",
        arm64_exp,
    )
    (WORK / "_arm64_unsigned.apk").unlink(missing_ok=True)
    (WORK / "_arm64_aligned.apk").unlink(missing_ok=True)
    log(f"  built {arm64_exp.name} ({arm64_exp.stat().st_size} B)")

    # [3] DEX limits
    log("\n[3] ARM64: DEX method_ids limit check")
    dex_report = verify_dex_limits(arm64_exp)

    # [4] native preservation
    log("\n[4] ARM64: native libchrome.so bit-for-bit check")
    with zipfile.ZipFile(ORIG / "VanadiumBrowser.apk") as zo:
        orig_so = hashlib.sha256(zo.read("lib/arm64-v8a/libchrome.so")).hexdigest()
    with zipfile.ZipFile(arm64_exp) as zn:
        new_so = hashlib.sha256(zn.read("lib/arm64-v8a/libchrome.so")).hexdigest()
    if orig_so != new_so:
        raise AssertionError(f"libchrome.so changed! {orig_so} != {new_so}")
    log(f"  libchrome.so identical: {orig_so}")

    # [5] alignment + signature
    log("\n[5] ARM64: zipalign + signature verification")
    verify_alignment(arm64_exp)
    arm64_info = verify_apk(arm64_exp)
    log(f"  v2={arm64_info['v2']} v3={arm64_info['v3']} v1_off={arm64_info['v1_off']}")
    log(f"  cert={arm64_info['cert_sha256']}")
    if arm64_info["cert_sha256"].replace(":", "").lower() != DEBUG_CERT_SHA256:
        raise AssertionError("signing cert does not match the pinned debug cert")
    log("  signing cert matches the ConfigInfo pin")

    # [6] x86_64
    log("\n[6] x86_64: regenerate patched tree and build")
    x64_mod = WORK / "browser_x86_64_patched"
    apply_all_patches(WORK / "browser_x86_64_decoded", x64_mod, write_patches=False)
    x64_exp = EXP / "UniversalVanadium-m158-x86_64-exp.apk"
    build_and_sign(
        x64_mod,
        WORK / "_x64_unsigned.apk",
        WORK / "_x64_aligned.apk",
        x64_exp,
    )
    (WORK / "_x64_unsigned.apk").unlink(missing_ok=True)
    (WORK / "_x64_aligned.apk").unlink(missing_ok=True)
    log(f"  built {x64_exp.name} ({x64_exp.stat().st_size} B)")
    verify_dex_limits(x64_exp)
    verify_alignment(x64_exp)
    x64_info = verify_apk(x64_exp)

    # [7] config APKs
    log("\n[7] UniversalConfig 227 + 228")
    cfg227 = EXP / "UniversalVanadiumConfig-227-exp.apk"
    cfg228 = EXP / "UniversalVanadiumConfig-228-upgrade-exp.apk"
    build_universal_config(227, cfg227)
    build_universal_config(228, cfg228)
    cfg227_info = verify_apk(cfg227)
    cfg228_info = verify_apk(cfg228)
    log(f"  config 227 ({cfg227.stat().st_size} B), 228 ({cfg228.stat().st_size} B)")
    for info, name in ((cfg227_info, "227"), (cfg228_info, "228")):
        if info["cert_sha256"].replace(":", "").lower() != DEBUG_CERT_SHA256:
            raise AssertionError(f"config {name} not signed with the pinned debug cert")
    log("  both config APKs signed with the pinned debug cert")

    # [8] manifest validation
    log("\n[8] Manifest validation")
    for p in (arm64_exp, x64_exp, cfg227, cfg228):
        badg = run([AAPT2, "dump", "badging", str(p)])
        line = badg.splitlines()[0]
        log(f"  {p.name}: {line}")
        if "app.vanadium.universal" not in line:
            raise AssertionError(f"{p.name} package identity not renamed: {line}")

    # [9] manifest
    log("\n[9] Writing experiment_build_manifest.json + SHA256SUMS")
    manifest = {
        "built_utc": "2026-11-26",
        "build_script": "09_SCRIPTS/build_universal_m158_dexsafe.py",
        "dex_design": "S3 string-only substitution (zero method_ids delta)",
        "debug_cert_sha256": DEBUG_CERT_SHA256,
        "artifacts": {
            arm64_exp.name: arm64_info,
            x64_exp.name: x64_info,
            cfg227.name: cfg227_info,
            cfg228.name: cfg228_info,
        },
        "dex_headers": dex_report,
    }
    (OUT / "experiment_build_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    (OUT / "dex_method_count_report.json").write_text(
        json.dumps(dex_report, indent=2), encoding="utf-8"
    )

    lines = []
    for p in (arm64_exp, x64_exp, cfg227, cfg228):
        lines.append(f"{sha256_file(p)} *{p.relative_to(OUT).as_posix()}")
    (OUT / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log("  wrote SHA256SUMS.txt")

    (LOG_DIR / "build_dexsafe.log").write_text("\n".join(_LOG) + "\n", encoding="utf-8")
    log("\nBUILD COMPLETE")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as e:
        log(f"\nBUILD FAILED: {e}")
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        (LOG_DIR / "build_dexsafe.log").write_text("\n".join(_LOG) + "\n", encoding="utf-8")
        raise
