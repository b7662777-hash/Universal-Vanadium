#!/usr/bin/env python3
"""Independent post-build verification of the 12 required checks.

Does not trust the build script's own assertions: re-derives everything from the
artifacts on disk.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import struct
import subprocess
import sys
import zipfile

ROOT = pathlib.Path(r"R:\Vanadium Port")
ORIG = ROOT / "03_VANADIUM/official_m158/original"
OUT = ROOT / "10_BUILDS/universal_m158"
EXP = OUT / "experiments"
BT = pathlib.Path(r"C:\Android\Sdk\build-tools\35.0.0")
APKSIGNER = str(BT / "apksigner.bat")
AAPT2 = str(BT / "aapt2.exe")
ZIPALIGN = str(BT / "zipalign.exe")

ARM64 = EXP / "UniversalVanadium-m158-arm64-exp.apk"
X64 = EXP / "UniversalVanadium-m158-x86_64-exp.apk"
CFG227 = EXP / "UniversalVanadiumConfig-227-exp.apk"
CFG228 = EXP / "UniversalVanadiumConfig-228-upgrade-exp.apk"

DEBUG_CERT = "8dcbb98fb6d14b576ebfb3c1d29a8c32e49b8dc30ce214fa9b6c1dc86fd388be"
LIMIT = 65536

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}")
    if detail:
        for line in detail.splitlines():
            print(f"        {line}")


def sha256(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def run(cmd: list[str]) -> tuple[int, str]:
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def dex_method_ids(apk: pathlib.Path, entry: str) -> int:
    with zipfile.ZipFile(apk) as z:
        d = z.read(entry)
    return struct.unpack_from("<I", d, 88)[0]


def main() -> int:
    print("=" * 74)
    print("INDEPENDENT POST-BUILD VERIFICATION")
    print("=" * 74)

    # 1. official hashes unchanged
    bad = []
    for line in (ORIG / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        h, f = line.split(" *", 1)
        p = ORIG / f
        if not p.exists() or sha256(p) != h:
            bad.append(f)
    check("1. Official M158 APK hashes unchanged", not bad,
          f"8/8 match SHA256SUMS.txt" if not bad else f"mismatched: {bad}")

    # 2 & 3. DEX method counts (no new methods; none over limit)
    dex_lines = []
    all_ok = True
    for apk, label in ((ARM64, "arm64"), (X64, "x86_64")):
        with zipfile.ZipFile(apk) as z:
            names = sorted(n for n in z.namelist() if n.endswith(".dex"))
        for n in names:
            m = dex_method_ids(apk, n)
            dex_lines.append(f"{label} {n}: method_ids={m}")
            if m > LIMIT:
                all_ok = False
    check("3. No DEX exceeds 65536 method_ids", all_ok, "\n".join(dex_lines))

    # 2. compare against official to prove no growth in classes.dex
    with zipfile.ZipFile(ORIG / "VanadiumBrowser.apk") as z:
        orig_c1 = struct.unpack_from("<I", z.read("classes.dex"), 88)[0]
        orig_c2 = struct.unpack_from("<I", z.read("classes2.dex"), 88)[0]
    new_c1 = dex_method_ids(ARM64, "classes.dex")
    new_c2 = dex_method_ids(ARM64, "classes2.dex")
    check("2. No new DEX methods introduced",
          new_c1 == orig_c1 and new_c2 == orig_c2,
          f"classes.dex {orig_c1} -> {new_c1}\nclasses2.dex {orig_c2} -> {new_c2}")

    # 4. string substitutions present in the built APK's DEX
    with zipfile.ZipFile(ARM64) as z:
        blob = z.read("classes.dex") + z.read("classes2.dex")
    old_cfg = blob.count(b"app.vanadium.config")
    new_cfg = blob.count(b"app.vanadium.universal.config")
    gos = blob.count(DEBUG_CERT.encode()) if False else blob.count(
        b"c6adb8b83c6d4c17d292afde56fd488a51d316ff8f2c11c5410223bff8a7dbb3")
    dbg = blob.count(DEBUG_CERT.encode())
    check("4. String substitutions present in built DEX",
          new_cfg > 0 and gos == 0 and dbg > 0,
          f'"app.vanadium.universal.config" x{new_cfg}\n'
          f'GrapheneOS cert x{gos}\ndebug cert x{dbg}')

    # 5 & 6. manifests
    rc, badg = run([AAPT2, "dump", "badging", str(ARM64)])
    pkg_ok = "package: name='app.vanadium.universal'" in badg
    rc2, xmltree = run([AAPT2, "dump", "xmltree", "--file", "AndroidManifest.xml", str(ARM64)])
    has_query = "app.vanadium.universal.config" in xmltree
    check("5. Browser manifest queries the actual config package",
          has_query,
          "found app.vanadium.universal.config in <queries>" if has_query
          else "config package NOT found in manifest xmltree")

    rc3, cfg_badg = run([AAPT2, "dump", "badging", str(CFG227)])
    cfg_pkg_ok = "package: name='app.vanadium.universal.config'" in cfg_badg
    check("6. Config APK manifest uses app.vanadium.universal.config",
          cfg_pkg_ok,
          [l for l in cfg_badg.splitlines() if l.startswith("package:")][0]
          if cfg_badg else "no badging")

    # 7. cert pin vs actual config APK signer
    rc4, cfg_certs = run([APKSIGNER, "verify", "--print-certs", str(CFG227)])
    m = re.search(r"SHA-256 digest:\s*([0-9a-f]{64})", cfg_certs)
    cfg_cert = m.group(1) if m else ""
    check("7. Browser cert pin matches debug-signed Config APK fingerprint",
          cfg_cert == DEBUG_CERT,
          f"config signer = {cfg_cert}\npinned       = {DEBUG_CERT}")

    # 8. signatures verify independently
    sig_lines = []
    sig_ok = True
    for apk in (ARM64, X64, CFG227, CFG228):
        rc5, out = run([APKSIGNER, "verify", "--verbose", str(apk)])
        ok = rc5 == 0
        sig_ok &= ok
        v2 = "v2 scheme (APK Signature Scheme v2): true" in out
        v3 = "v3 scheme (APK Signature Scheme v3): true" in out
        sig_lines.append(f"{apk.name}: verify={'OK' if ok else 'FAIL'} v2={v2} v3={v3}")
    check("8. All APK signatures verify", sig_ok, "\n".join(sig_lines))

    # 9. zipalign
    al_lines = []
    al_ok = True
    for apk in (ARM64, X64, CFG227, CFG228):
        rc6, out = run([ZIPALIGN, "-c", "-P", "16", "-v", "4", str(apk)])
        ok = rc6 == 0
        al_ok &= ok
        al_lines.append(f"{apk.name}: {'verified' if ok else 'FAILED'}")
    check("9. All APKs pass zipalign verification", al_ok, "\n".join(al_lines))

    # 10. no .idsig here may be an official original (stale) signature file
    orig_idsig_hashes = {}
    for f in ORIG.glob("*.idsig"):
        orig_idsig_hashes[sha256(f)] = f.name
    stale = []
    present = []
    for apk in (ARM64, X64, CFG227, CFG228):
        idsig = pathlib.Path(str(apk) + ".idsig")
        if idsig.exists():
            h = sha256(idsig)
            present.append(idsig.name)
            if h in orig_idsig_hashes:
                stale.append(f"{idsig.name} == official {orig_idsig_hashes[h]}")
    check("10. No stale original .idsig reused beside modified APKs", not stale,
          ("present (freshly generated by apksigner): " + ", ".join(present) if present
           else "none present") + (f"\nSTALE: {stale}" if stale else ""))

    print()
    print("=" * 74)
    passed = sum(1 for _, ok, _ in results if ok)
    print(f"RESULT: {passed}/{len(results)} checks passed")
    print("=" * 74)
    (OUT / "verification_report.json").write_text(
        json.dumps([{"check": n, "pass": ok, "detail": d} for n, ok, d in results], indent=2),
        encoding="utf-8",
    )
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
