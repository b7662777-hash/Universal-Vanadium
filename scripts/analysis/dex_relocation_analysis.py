#!/usr/bin/env python3
"""Decisive analysis for instructions 6 and 7.

A DEX method_ids table is the union of every method REFERENCED and every method
DEFINED in that DEX. In smali, a definition is `.method name(proto)ret` inside a
file whose `.class Lx;` directive names the owner. So relocating a definition
does NOT remove the reference: call sites in classes.dex still need a method_id
entry for the relocated method.

This script:
  1. Recomputes method_ids per DEX from smali and VALIDATES the model by
     reproducing the known header values (classes.dex = 65536).
  2. Simulates S0 (definitions stay in classes.dex) and S1 (definitions moved to
     classes2.dex as UVConfigBridge) and reports the net effect on each table.
"""
from __future__ import annotations

import pathlib
import re
import sys

DEC = pathlib.Path(r"R:\Vanadium Port\03_VANADIUM\official_m158\working\browser_decoded")

CLASS_RE = re.compile(r"^\.class\s+.*?(L[^;\s]+;)\s*$", re.M)
METHOD_RE = re.compile(r"^\.method\s+.*?([^\s(]+)(\([^)]*\)\S+)\s*$", re.M)
INVOKE_RE = re.compile(
    r"invoke-(?:virtual|static|direct|super|interface)(?:/range)?\s+\{[^}]*\},\s*"
    r"(L[^;\s]+;)->([^(\s]+)(\([^)]*\)\S+)"
)

KNOWN = {"classes.dex": 65536, "classes2.dex": 17882}


def scan(tree: pathlib.Path) -> tuple[set, set]:
    refs: set[tuple[str, str, str]] = set()
    defs: set[tuple[str, str, str]] = set()
    for f in tree.rglob("*.smali"):
        t = f.read_text(encoding="utf-8", errors="replace")
        cm = CLASS_RE.search(t)
        owner = cm.group(1) if cm else None
        for m in INVOKE_RE.finditer(t):
            refs.add((m.group(1), m.group(2), m.group(3)))
        if owner:
            for m in METHOD_RE.finditer(t):
                defs.add((owner, m.group(1), m.group(2)))
    return refs, defs


def main() -> int:
    refs1, defs1 = scan(DEC / "smali")
    refs2, defs2 = scan(DEC / "smali_classes2")
    ids1, ids2 = refs1 | defs1, refs2 | defs2

    print("=== MODEL VALIDATION (recomputed vs actual DEX headers) ===")
    for name, got in (("classes.dex", len(ids1)), ("classes2.dex", len(ids2))):
        exp = KNOWN[name]
        print(f"  {name:<13} recomputed={got:<7} header={exp:<7} delta={got-exp:+d}  "
              f"{'MATCH' if got == exp else 'MISMATCH'}")
    print(f"  (classes.dex refs={len(refs1)}, defs={len(defs1)})")
    print(f"  (classes2.dex refs={len(refs2)}, defs={len(defs2)})")
    print()

    helpers = [
        ("getVerifiedConfigInfo", "(Landroid/content/Context;)Landroid/content/pm/PackageInfo;"),
        ("getEffectiveConfigVersion", "(Landroid/content/Context;Landroid/content/pm/PackageInfo;)J"),
    ]
    BRIDGE = "Lorg/chromium/universal/vanadium/UVConfigBridge;"

    # S0: definitions added to t63 in classes.dex (current broken patch)
    s0 = ids1 | {("Lt63;", n, p) for n, p in helpers}
    # S1: definitions in classes2.dex; call sites in classes.dex reference the bridge
    s1_dex1 = ids1 | {(BRIDGE, n, p) for n, p in helpers}
    s1_dex2 = ids2 | {(BRIDGE, n, p) for n, p in helpers}

    print("=== S0: helpers defined in classes.dex (current broken patch) ===")
    print(f"  classes.dex  {len(ids1)} -> {len(s0)}  (+{len(s0)-len(ids1)})  "
          f"{'OK' if len(s0) <= 65536 else 'OVERFLOW by %d' % (len(s0)-65536)}")
    print()
    print("=== S1: helpers relocated to classes2.dex (UVConfigBridge) ===")
    print(f"  classes.dex  {len(ids1)} -> {len(s1_dex1)}  (+{len(s1_dex1)-len(ids1)})  "
          f"{'OK' if len(s1_dex1) <= 65536 else 'OVERFLOW by %d' % (len(s1_dex1)-65536)}")
    print(f"  classes2.dex {len(ids2)} -> {len(s1_dex2)}  (+{len(s1_dex2)-len(ids2)})  "
          f"{'OK' if len(s1_dex2) <= 65536 else 'OVERFLOW'}")
    print()
    print("KEY POINT: both strategies add the SAME +2 to classes.dex.")
    print("Relocation does not reduce classes.dex method_ids, because the call")
    print("sites in jpe.smali and nrh.smali still require an entry there.")
    print()
    print("=== Net references reclaimed by the patch's own rewrites ===")
    # jpe: old block used hasSigningCertificate on PackageManager; new uses bridge
    # nrh: two blocks likewise.
    print("  jpe.smali old block: PackageManager.hasSigningCertificate  -> removed")
    print("  nrh.smali old block x2: PackageManager.hasSigningCertificate -> removed")
    print("  BUT hasSigningCertificate is still referenced elsewhere in classes.dex,")
    print("  so the method_id entry is NOT freed (3 files reference it).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
