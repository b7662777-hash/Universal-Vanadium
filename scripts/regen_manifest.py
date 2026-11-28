#!/usr/bin/env python3
"""Regenerate the master experiment manifest + SHA256SUMS after the config fix."""
from __future__ import annotations

import hashlib
import json
import struct
import zipfile
from pathlib import Path

OUT = Path(r"r:\Vanadium Port\10_BUILDS\universal_m158")
EXP = OUT / "experiments"
DEX_LIMIT = 65536


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def dex_headers(p: Path) -> dict:
    out = {}
    with zipfile.ZipFile(p) as z:
        for n in sorted(x for x in z.namelist() if x.endswith(".dex")):
            d = z.read(n)
            m = struct.unpack_from("<I", d, 88)[0]
            out[n] = {"method_ids": m, "within_limit": m <= DEX_LIMIT}
    return out


def main() -> int:
    arts = [
        "UniversalVanadium-m158-arm64-exp.apk",
        "UniversalVanadium-m158-x86_64-exp.apk",
        "UniversalVanadiumConfig-227-exp.apk",
        "UniversalVanadiumConfig-228-upgrade-exp.apk",
    ]
    manifest = {
        "built_utc": "2026-11-26",
        "build_script": "09_SCRIPTS/build_universal_m158_dexsafe.py",
        "dex_design": "S3 string-only substitution (zero method_ids delta)",
        "debug_cert_sha256": "8dcbb98fb6d14b576ebfb3c1d29a8c32e49b8dc30ce214fa9b6c1dc86fd388be",
        "artifacts": {},
    }
    lines = []
    for name in arts:
        p = EXP / name
        if not p.exists():
            raise SystemExit(f"missing {p}")
        entry = {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
        if name.endswith(".apk") and "Config" not in name:
            entry["dex_headers"] = dex_headers(p)
        manifest["artifacts"][name] = entry
        lines.append(f"{entry['sha256']} *experiments/{name}")
        print(f"{name}: {entry['bytes']} B  {entry['sha256']}")

    (OUT / "experiment_build_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    (OUT / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\nwrote experiment_build_manifest.json + SHA256SUMS.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
