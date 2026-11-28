#!/usr/bin/env python3
"""Verify the S3 string-only substitutions landed in the patched tree."""
from __future__ import annotations

import pathlib
import sys

TREE = pathlib.Path(
    r"R:\Vanadium Port\03_VANADIUM\official_m158\working\browser_arm64_patched"
)

OLD_CFG = '"app.vanadium.config"'
NEW_CFG = '"app.vanadium.universal.config"'
OLD_BROWSER = '"app.vanadium.browser"'
NEW_BROWSER = '"app.vanadium.universal"'
GRAPHENEOS_CERT = "c6adb8b83c6d4c17d292afde56fd488a51d316ff8f2c11c5410223bff8a7dbb3"
DEBUG_CERT = "8dcbb98fb6d14b576ebfb3c1d29a8c32e49b8dc30ce214fa9b6c1dc86fd388be"


def main() -> int:
    old_cfg = new_cfg = old_br = new_br = 0
    gos_cert = dbg_cert = 0
    hits: list[tuple[str, int, int]] = []

    files = list((TREE / "smali").rglob("*.smali"))
    files += list((TREE / "smali_classes2").rglob("*.smali"))

    for f in files:
        s = f.read_text(encoding="utf-8", errors="replace")
        a, b = s.count(OLD_CFG), s.count(NEW_CFG)
        c, d = s.count(OLD_BROWSER), s.count(NEW_BROWSER)
        old_cfg += a
        new_cfg += b
        old_br += c
        new_br += d
        gos_cert += s.count(GRAPHENEOS_CERT)
        dbg_cert += s.count(DEBUG_CERT)
        if a or b or c or d:
            hits.append((f.name, a, b))

    print("=== STRING SUBSTITUTION VERIFICATION (patched smali tree) ===")
    print(f'  residual  "app.vanadium.config"            : {old_cfg}')
    print(f'  present   "app.vanadium.universal.config"    : {new_cfg}')
    print(f'  residual  "app.vanadium.browser"             : {old_br}')
    print(f'  present   "app.vanadium.universal"           : {new_br}')
    print()
    print("=== CERTIFICATE PIN ===")
    print(f"  GrapheneOS cert occurrences : {gos_cert}")
    print(f"  debug cert occurrences      : {dbg_cert}")
    print()
    if hits:
        print("=== FILES TOUCHED ===")
        for n, a, b in hits:
            print(f"  {n}: old_cfg={a} new_cfg={b}")

    ok = True
    if old_cfg != 0:
        print("\nFAIL: residual app.vanadium.config remains")
        ok = False
    if new_cfg == 0:
        print("\nFAIL: no universal.config substitution found")
        ok = False
    if gos_cert != 0:
        print("\nFAIL: GrapheneOS cert pin still present")
        ok = False
    if dbg_cert == 0:
        print("\nFAIL: debug cert pin absent")
        ok = False

    print("\nRESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
