#!/usr/bin/env python3
"""Find the SAFEST possible classes to relocate from classes.dex to classes2.dex.

Ideal relocation candidate: a class DEFINED in classes.dex (smali/) whose every
reference comes from classes2.dex (smali_classes2/). Moving it to classes2.dex is
semantically a no-op (same classloader, same name) and strictly reduces
classes.dex method_ids, because:
  - classes.dex loses the N definition entries
  - classes2.dex already had the N cross-DEX reference entries, now local
  - classes.dex keeps ZERO references to it
No code in classes.dex can break, because nothing in classes.dex mentions it.
"""
from __future__ import annotations

import pathlib
import re
import sys

DEC = pathlib.Path(r"R:\Vanadium Port\03_VANADIUM\official_m158\working\browser_decoded")
SMALI = DEC / "smali"
SMALI2 = DEC / "smali_classes2"

CLASS_RE = re.compile(r"^\.class\s+.*?(L[^;\s]+;)\s*$", re.M)
METHOD_RE = re.compile(r"^\.method\s+", re.M)
TYPE_REF_RE = re.compile(r"(L[^;\s()]+;)")


def collect(root: pathlib.Path) -> tuple[dict[str, int], set[str]]:
    """Return {owner: method_count} for classes defined here, and all type refs."""
    defined: dict[str, int] = {}
    refs: set[str] = set()
    for f in root.rglob("*.smali"):
        t = f.read_text(encoding="utf-8", errors="replace")
        cm = CLASS_RE.search(t)
        if cm:
            defined[cm.group(1)] = len(METHOD_RE.findall(t))
        for m in TYPE_REF_RE.finditer(t):
            refs.add(m.group(1))
    return defined, refs


def main() -> int:
    def1, refs1 = collect(SMALI)
    def2, refs2 = collect(SMALI2)

    # classes defined in classes.dex, referenced ONLY from classes2.dex
    only_from_2 = [
        (o, n) for o, n in def1.items()
        if o not in refs1 and o in refs2 and o not in def2
    ]
    only_from_2.sort(key=lambda x: -x[1])

    print(f"classes defined in classes.dex      : {len(def1)}")
    print(f"classes defined in classes2.dex     : {len(def2)}")
    print(f"defined in classes.dex, referenced ONLY from classes2.dex : {len(only_from_2)}")
    print()
    print("=== Best relocation candidates (frees method_ids from classes.dex, zero risk) ===")
    total = 0
    for o, n in only_from_2[:20]:
        print(f"   {n:>4} methods  {o}")
        total += n
    print(f"   top 20 would free {total} method_ids from classes.dex")
    print()

    # Also: classes referenced by NEITHER (dead) - report count only
    dead = [o for o in def1 if o not in refs1 and o not in refs2]
    print(f"classes defined in classes.dex referenced by neither DEX (dead): {len(dead)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
