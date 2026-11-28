#!/usr/bin/env python3
"""Find relocatable leaf classes in classes.dex to free method_ids headroom.

Moving a class DEFINITION from smali/ (classes.dex) to smali_classes2/
(classes2.dex) removes its method_id entries from classes.dex -- but ONLY if no
code remaining in classes.dex references that class. Any inbound reference from
classes.dex keeps the entry alive (and would also make it a cross-DEX ref).

We therefore look for classes that are:
  - defined in smali/ (classes.dex)
  - never referenced by any OTHER file in smali/
  - small (few methods) and self-contained
"""
from __future__ import annotations

import pathlib
import re
import sys

DEC = pathlib.Path(r"R:\Vanadium Port\03_VANADIUM\official_m158\working\browser_decoded")
SMALI = DEC / "smali"

CLASS_RE = re.compile(r"^\.class\s+.*?(L[^;\s]+;)\s*$", re.M)
METHOD_RE = re.compile(r"^\.method\s+", re.M)
# any type reference Lfoo/bar;
TYPE_REF_RE = re.compile(r"(L[^;\s(]+;)")


def main() -> int:
    files = list(SMALI.rglob("*.smali"))
    owner_of: dict[pathlib.Path, str] = {}
    methods_of: dict[str, int] = {}
    for f in files:
        t = f.read_text(encoding="utf-8", errors="replace")
        cm = CLASS_RE.search(t)
        if not cm:
            continue
        owner = cm.group(1)
        owner_of[f] = owner
        methods_of[owner] = len(METHOD_RE.findall(t))

    # inbound references: for each file, which OTHER owners' types does it mention
    inbound: dict[str, set[str]] = {o: set() for o in methods_of}
    for f in files:
        t = f.read_text(encoding="utf-8", errors="replace")
        me = owner_of.get(f)
        for m in TYPE_REF_RE.finditer(t):
            tgt = m.group(1)
            if tgt in inbound and tgt != me:
                inbound[tgt].add(me)

    leaves = [(o, methods_of[o]) for o, src in inbound.items() if not src]
    leaves.sort(key=lambda x: x[1])

    print(f"classes.dex classes defined: {len(methods_of)}")
    print(f"leaf classes (zero inbound refs from classes.dex): {len(leaves)}")
    print()
    print("=== Smallest self-contained leaf classes (best relocation candidates) ===")
    total = 0
    for o, n in leaves[:25]:
        print(f"   {n:>4} methods  {o}")
        total += n
    print(f"   ... first 25 free {total} method_ids")
    print()
    print("=== Largest leaves (single-move headroom) ===")
    for o, n in sorted(leaves, key=lambda x: -x[1])[:10]:
        print(f"   {n:>4} methods  {o}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
