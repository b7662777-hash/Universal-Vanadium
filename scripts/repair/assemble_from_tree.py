#!/usr/bin/env python3
"""Assemble + align + sign + verify from an ALREADY-PATCHED smali tree.

`build_universal_m158_repaired.py` regenerates the whole tree from the clean
decode every time (~6 min for x86_64).  When only the generated
`uv/repair/ApiGuard.smali` changed, this skips the regeneration and goes
straight to apktool, which saves most of the wall clock.

    python 09_SCRIPTS/repair/assemble_from_tree.py --arch x86_64

It performs the same post-build verification as the full build: DEX method_id
limits, zip alignment, signature + pinned debug cert, and the native library
hash versus the official APK.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "09_SCRIPTS"))

import build_universal_m158_dexsafe as B  # noqa: E402

ARCHES = {
    "x86_64": (ROOT / "03_VANADIUM/official_m158/working/browser_x86_64_repaired",
               ROOT / "10_BUILDS/universal_m158/debugging/repaired_browser-x86_64.apk"),
    "arm64": (ROOT / "03_VANADIUM/official_m158/working/browser_arm64_repaired",
              ROOT / "10_BUILDS/universal_m158/debugging/repaired_browser.apk"),
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arch", choices=sorted(ARCHES), default="x86_64")
    a = ap.parse_args()

    tree, out = ARCHES[a.arch]
    if not tree.is_dir():
        raise SystemExit(f"no patched tree at {tree}")
    sys.path.insert(0, str(ROOT / "09_SCRIPTS/analysis"))
    import check_apiguard  # noqa: E402
    rc = check_apiguard.main(tree / "smali_classes2/uv/repair/ApiGuard.smali")
    if rc != 0:
        raise SystemExit("ApiGuard.smali failed validation — refusing to assemble")
    raw = tree.parent / f"_{a.arch}_rep_unsigned.apk"
    ali = tree.parent / f"_{a.arch}_rep_aligned.apk"

    print(f"[{a.arch}] assemble/align/sign {tree.name} -> {out.name}", flush=True)
    B.build_and_sign(tree, raw, ali, out)
    raw.unlink(missing_ok=True)
    ali.unlink(missing_ok=True)
    print(f"  built {out} ({out.stat().st_size} B)", flush=True)

    B.verify_dex_limits(out)
    B.verify_alignment(out)
    info = B.verify_apk(out)
    print(f"  v2={info['v2']} v3={info['v3']} cert={info['cert_sha256']}", flush=True)
    if info["cert_sha256"].replace(":", "").lower() != B.DEBUG_CERT_SHA256:
        raise SystemExit("APK is not signed with the pinned debug cert")
    return 0


if __name__ == "__main__":
    sys.exit(main())
