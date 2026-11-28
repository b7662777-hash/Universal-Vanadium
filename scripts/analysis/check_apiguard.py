#!/usr/bin/env python3
"""Static check for the generated uv.repair.ApiGuard helpers.

The ART verifier rejects a class whose method contains an invoke with the wrong
number of argument registers:

    VerifyError: ... Rejecting invocation, expected 16 argument registers,
                 method signature has 17 or more

That mistake is easy to make because a `long`/`double` parameter occupies two
registers, so the register list of an invoke is not simply p0..pN.  This script
re-derives the expected width from each target descriptor and compares it with
what the smali actually emits.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

INVOKE_RE = re.compile(
    r"^\s*(?P<op>invoke-\w+(?:/range)?)\s+(?P<regs>\{[^}]*\}),\s+(?P<ref>L[^;]+;->\S+)$"
)


def split_desc(desc: str):
    params, ret = desc[1:].split(")", 1)
    out, i = [], 0
    while i < len(params):
        j = i
        while params[j] == "[":
            j += 1
        if params[j] == "L":
            j = params.index(";", j) + 1
        else:
            j += 1
        out.append(params[i:j])
        i = j
    return out, ret


def widths(types):
    return sum(2 if t in ("J", "D") else 1 for t in types)


def main(path: Path) -> int:
    text = path.read_text(encoding="utf-8")
    problems = 0
    current = None
    for line in text.splitlines():
        m = re.match(r"^\.method public static (m\d+)(\(.*\))", line)
        if m:
            current = (m.group(1), split_desc(m.group(2)))
            continue
        if line.startswith(".end method"):
            current = None
            continue
        bm = re.match(r"^\s*(if-\S+)\s+[^:]+:(old\d+|new\d+|real\d*)\s*$", line)
        if bm and current is not None:
            op, lbl = bm.group(1), bm.group(2)
            if lbl.startswith("old") and op != "if-lt":
                problems += 1
                print(f"  BRANCH  {current[0]}: '{op} -> :{lbl}' is inverted (must be if-lt for :old)")
            elif (lbl.startswith("new") or lbl.startswith("real")) and op != "if-ge":
                problems += 1
                print(f"  BRANCH  {current[0]}: '{op} -> :{lbl}' is inverted (must be if-ge for :{lbl})")
        im = INVOKE_RE.match(line)
        if not im or current is None:
            continue
        name, (_hparams, _hret) = current
        ref = im["ref"]
        desc = "(" + ref.split("(", 1)[1]
        rparams, _rret = split_desc(desc)
        # An instance target also needs the receiver register; a static one does
        # not.  Comparing only the declared parameters flagged correct helpers.
        need = widths(rparams)
        if not im["op"].startswith("invoke-static"):
            need += 1
        regs = im["regs"].strip("{}")
        if im["op"].endswith("/range"):
            start, end = [r.strip().lstrip("p") for r in regs.split("..")]
            got = int(end) - int(start) + 1
        else:
            got = len([r for r in regs.split(",") if r.strip()])
        if got != need:
            problems += 1
            print(f"  WIDTH   {name}: {ref} needs {need} regs, emits {got}")
    print(f"{path.name}: {'OK' if problems == 0 else str(problems) + ' problem(s)'}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
