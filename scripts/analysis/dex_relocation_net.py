#!/usr/bin/env python3
"""Compute the exact net method_ids delta in classes.dex for relocating each class.

Moving a class C from smali/ (classes.dex) to smali_classes2/ (classes2.dex):
  - classes.dex loses C's method DEFINITIONS
  - but keeps an entry for every C method still CALLED from classes.dex
  - and loses C's outbound refs that no other classes.dex file uses

net_freed = (defs_C - inbound_C) + outbound_exclusive_C
"""
from __future__ import annotations

import pathlib
import re
import sys
from collections import defaultdict

DEC = pathlib.Path(r"R:\Vanadium Port\03_VANADIUM\official_m158\working\browser_decoded")
SMALI = DEC / "smali"

CLASS_RE = re.compile(r"^\.class\s+.*?(L[^;\s]+;)\s*$", re.M)
METHOD_RE = re.compile(r"^\.method\s+.*?([^\s(]+)(\([^)]*\)\S+)\s*$", re.M)
INVOKE_RE = re.compile(
    r"invoke-(?:virtual|static|direct|super|interface)(?:/range)?\s+\{[^}]*\},\s*"
    r"(L[^;\s]+;)->([^(\s]+)(\([^)]*\)\S+)"
)


def main() -> int:
    defs: dict[str, set] = {}
    refs: dict[str, set] = {}
    for f in SMALI.rglob("*.smali"):
        t = f.read_text(encoding="utf-8", errors="replace")
        cm = CLASS_RE.search(t)
        if not cm:
            continue
        o = cm.group(1)
        defs[o] = {(m.group(1), m.group(2)) for m in METHOD_RE.finditer(t)}
        refs[o] = {(m.group(1), m.group(2), m.group(3)) for m in INVOKE_RE.finditer(t)}

    ref_owners: dict[tuple, set] = defaultdict(set)
    for o, r in refs.items():
        for x in r:
            ref_owners[x].add(o)

    rows = []
    for o, d in defs.items():
        inbound = 0
        for (name, proto) in d:
            if ref_owners.get((o, name, proto), set()) - {o}:
                inbound += 1
        net_methods = len(d) - inbound
        outbound = refs[o] - {(o, n, p) for (n, p) in d}
        out_excl = sum(1 for x in outbound if ref_owners[x] == {o})
        rows.append((net_methods + out_excl, o, len(d), inbound, out_excl))

    rows.sort(key=lambda x: -x[0])
    print("=== Top relocation candidates: net method_ids FREED from classes.dex ===")
    for nf, o, nd, ib, oe in rows[:15]:
        print(f"  net_freed={nf:>4}  methods={nd:>4}  inbound={ib:>4}  out_excl={oe:>4}  {o}")
    print()
    for nf, o, nd, ib, oe in rows:
        if o == "Lt63;":
            print(f"  Lt63; -> net_freed={nf}  methods={nd}  inbound={ib}  out_excl={oe}")
            break
    print()
    print("=== Budget arithmetic for the chosen design ===")
    print("  classes.dex baseline = 65536 (zero headroom)")
    print("  +2  UVConfigBridge.getVerifiedConfigInfo / getEffectiveConfigVersion refs")
    print("  -1  Ltrh;->c(...) freed (exclusive to jpe/nrh, removed by rewrite)")
    print("  -N  class relocation")
    print("  need N >= 1 to land at or below 65536")
    return 0


if __name__ == "__main__":
    sys.exit(main())
