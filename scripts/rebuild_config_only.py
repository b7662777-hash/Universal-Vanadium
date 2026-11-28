#!/usr/bin/env python3
"""Rebuild ONLY the UniversalConfig experiment APKs after the versionCode fix.

The 228 upgrade APK was previously byte-identical to 227 because versionCode is
carried in AndroidManifest.xml, not apktool.yml. This rebuilds both configs and
asserts they differ and carry the correct versionCode.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(r"r:\Vanadium Port")
SCRIPT = ROOT / "09_SCRIPTS/build_universal_m158_dexsafe.py"

spec = importlib.util.spec_from_file_location("uv_dexsafe", SCRIPT)
uv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(uv)


def main() -> int:
    uv.EXP.mkdir(parents=True, exist_ok=True)

    cfg227 = uv.EXP / "UniversalVanadiumConfig-227-exp.apk"
    cfg228 = uv.EXP / "UniversalVanadiumConfig-228-upgrade-exp.apk"

    uv.log("[cfg] rebuilding 227")
    uv.build_universal_config(227, cfg227)
    uv.log("[cfg] rebuilding 228")
    uv.build_universal_config(228, cfg228)

    info227 = uv.verify_apk(cfg227)
    info228 = uv.verify_apk(cfg228)

    for name, info, want in (("227", info227, "227"), ("228", info228, "228")):
        uv.log(f"  {name}: {info['badging']}")
        if f"versionCode='{want}'" not in info["badging"]:
            raise AssertionError(f"config {name} has wrong versionCode: {info['badging']}")

    if info227["sha256"] == info228["sha256"]:
        raise AssertionError("227 and 228 are byte-identical - versionCode not applied")
    uv.log(f"  227 sha256={info227['sha256']}")
    uv.log(f"  228 sha256={info228['sha256']}")
    uv.log("  configs differ: OK")

    for info, name in ((info227, "227"), (info228, "228")):
        cert = info["cert_sha256"].replace(":", "").lower()
        if cert != uv.DEBUG_CERT_SHA256:
            raise AssertionError(f"config {name} cert mismatch: {cert}")
    uv.log("  both signed with the pinned debug cert")

    lines = []
    for p in (cfg227, cfg228):
        lines.append(f"{uv.sha256_file(p)} *experiments/{p.name}")
    (uv.OUT / "SHA256SUMS_config.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    uv.log("  wrote SHA256SUMS_config.txt")

    (uv.LOG_DIR / "rebuild_config.log").write_text("\n".join(uv._LOG) + "\n", encoding="utf-8")
    uv.log("CONFIG REBUILD COMPLETE")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as e:
        uv.log(f"CONFIG REBUILD FAILED: {e}")
        (uv.LOG_DIR / "rebuild_config.log").write_text("\n".join(uv._LOG) + "\n", encoding="utf-8")
        raise
