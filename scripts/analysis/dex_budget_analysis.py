#!/usr/bin/env python3
"""Focused reference-budget analysis to design a net-zero patch for classes.dex.

classes.dex sits at exactly 65536 method_ids (zero headroom). Therefore the ONLY
safe patch design is one whose net effect on classes.dex method_ids is <= 0.

This script determines:
  A. Which files in smali/ reference PackageManager.hasSigningCertificate
     (if all of them are rewritten away, that entry is freed: -1).
  B. Whether each API the replacement code needs is ALREADY present in
     classes.dex (so inlining costs 0 new method_ids).
"""
from __future__ import annotations

import pathlib
import re
import sys

DEC = pathlib.Path(r"R:\Vanadium Port\03_VANADIUM\official_m158\working\browser_decoded")
SMALI = DEC / "smali"

INVOKE_RE = re.compile(
    r"invoke-(?:virtual|static|direct|super|interface)(?:/range)?\s+\{[^}]*\},\s*"
    r"(L[^;\s]+;)->([^(\s]+)(\([^)]*\)\S+)"
)

NEEDED = [
    ("Landroid/content/pm/PackageManager;", "getPackageInfo", "(Ljava/lang/String;I)Landroid/content/pm/PackageInfo;"),
    ("Landroid/content/pm/PackageManager;", "hasSigningCertificate", "(Ljava/lang/String;[BI)Z"),
    ("Landroid/content/pm/PackageInfo;", "getLongVersionCode", "()J"),
    ("Landroid/content/Context;", "getPackageName", "()Ljava/lang/String;"),
    ("Ljava/lang/String;", "equals", "(Ljava/lang/Object;)Z"),
]


def main() -> int:
    refs: set[tuple[str, str, str]] = set()
    hsc_files: list[str] = []
    for f in SMALI.rglob("*.smali"):
        t = f.read_text(encoding="utf-8", errors="replace")
        for m in INVOKE_RE.finditer(t):
            refs.add((m.group(1), m.group(2), m.group(3)))
        if "hasSigningCertificate" in t:
            hsc_files.append(str(f.relative_to(SMALI)))

    print("=== A. Files in smali/ (classes.dex) referencing hasSigningCertificate ===")
    for f in hsc_files:
        print("   ", f)
    print(f"   total = {len(hsc_files)}")
    print()

    print("=== B. Are the needed APIs already referenced in classes.dex? ===")
    for tup in NEEDED:
        print(f"   {'PRESENT' if tup in refs else 'ABSENT ':8} {tup[0]}->{tup[1]}{tup[2]}")
    print()

    print("=== C. Net method_ids budget for classes.dex ===")
    print("   baseline = 65536 (header, zero headroom)")
    print("   Design A (1 bridge ref + inline version logic):")
    print("     +1  UVConfigBridge.getVerifiedConfigInfo reference")
    freed = 1 if len(hsc_files) <= 3 else 0
    print(f"     -{freed}  hasSigningCertificate freed (all {len(hsc_files)} usages rewritten)")
    print(f"     net = {1 - freed:+d}  -> {65536 + 1 - freed}")
    print()
    print("   Design B (no new methods; strings only):")
    print("     net = +0  -> 65536  (guaranteed to fit)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
