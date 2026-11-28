#!/usr/bin/env python3
"""Generate structured JSON and Markdown inventory for staged Vanadium APKs."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Dict, List


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def run_cmd(cmd: List[str]) -> str:
    if cmd and cmd[0].lower().endswith(".jar"):
        cmd = ["java", "-jar", *cmd]
    elif os.name == "nt" and cmd and cmd[0].lower().endswith((".bat", ".cmd")):
        if cmd[0].lower().endswith("apksigner.bat"):
            jar = Path(cmd[0]).parent / "lib" / "apksigner.jar"
            if jar.is_file():
                cmd = ["java", "-jar", str(jar), *cmd[1:]]
        else:
            cmd = ["cmd.exe", "/c", *cmd]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return res.stdout + ("\n" + res.stderr if res.stderr else "")


def parse_badging(text: str) -> Dict:
    info: Dict = {
        "package": None,
        "versionCode": None,
        "versionName": None,
        "platformBuildVersionName": None,
        "platformBuildVersionCode": None,
        "compileSdkVersion": None,
        "minSdkVersion": None,
        "targetSdkVersion": None,
        "originalPackage": None,
        "applicationLabel": None,
        "permissions": [],
        "usesFeatures": [],
        "nativeCode": [],
    }
    for line in text.splitlines():
        if line.startswith("package:"):
            for k in ("package", "versionCode", "versionName", "platformBuildVersionName", "platformBuildVersionCode", "compileSdkVersion"):
                key = "name" if k == "package" else k
                m = re.search(rf"{key}='([^']*)'", line)
                if m:
                    info[k] = m.group(1)
        elif line.startswith("sdkVersion:") or line.startswith("minSdkVersion:"):
            m = re.search(r"'([^']*)'", line)
            if m:
                info["minSdkVersion"] = m.group(1)
        elif line.startswith("targetSdkVersion:"):
            m = re.search(r"'([^']*)'", line)
            if m:
                info["targetSdkVersion"] = m.group(1)
        elif line.startswith("original-package:"):
            m = re.search(r"'([^']*)'", line)
            if m:
                info["originalPackage"] = m.group(1)
        elif line.startswith("application-label:"):
            m = re.search(r"'([^']*)'", line)
            if m:
                info["applicationLabel"] = m.group(1)
        elif line.startswith("uses-permission:") or line.startswith("uses-permission-sdk-23:"):
            m = re.search(r"name='([^']*)'", line)
            if m:
                info["permissions"].append(m.group(1))
        elif line.startswith("uses-feature") and "name=" in line:
            m = re.search(r"name='([^']*)'", line)
            if m:
                info["usesFeatures"].append(m.group(1))
        elif line.startswith("native-code:"):
            info["nativeCode"] = re.findall(r"'([^']+)'", line)
    return info


def parse_apksigner(text: str) -> Dict:
    schemes = {}
    for s in ("v1", "v2", "v3", "v3.1", "v4"):
        m = re.search(rf"Verified using {re.escape(s)} scheme [^:]*: (true|false)", text)
        if m:
            schemes[s] = m.group(1) == "true"
    cert_sha256 = None
    m = re.search(r"Signer #1 certificate SHA-256 digest:\s*([0-9a-fA-F]+)", text)
    if m:
        cert_sha256 = m.group(1)
    dn = None
    m = re.search(r"Signer #1 certificate DN:\s*(.+)", text)
    if m:
        dn = m.group(1).strip()
    key_alg = None
    m = re.search(r"Signer #1 key algorithm:\s*(.+)", text)
    if m:
        key_alg = m.group(1).strip()
    key_bits = None
    m = re.search(r"Signer #1 key size \(bits\):\s*(\d+)", text)
    if m:
        key_bits = int(m.group(1))
    return {
        "verifies": "Verifies" in text.splitlines(),
        "schemes": schemes,
        "signerDN": dn,
        "certSha256": cert_sha256,
        "keyAlgorithm": key_alg,
        "keySizeBits": key_bits,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project-root", required=True)
    ap.add_argument("--aapt2", required=True)
    ap.add_argument("--apksigner", required=True)
    args = ap.parse_args()

    root = Path(args.project_root)
    vanadium_dir = root / "03_VANADIUM"
    out_json = root / "04_APK_ANALYSIS" / "package_metadata" / "apk_inventory.json"
    out_md = root / "08_REPORTS" / "apk_inventory.md"

    apks = sorted(vanadium_dir.rglob("*.apk"))
    records = []
    for apk in apks:
        badging = parse_badging(run_cmd([args.aapt2, "dump", "badging", str(apk)]))
        sig = parse_apksigner(run_cmd([args.apksigner, "verify", "--verbose", "--print-certs", str(apk)]))
        with zipfile.ZipFile(apk) as z:
            entries = z.infolist()
            dex_files = [{"name": e.filename, "size": e.file_size} for e in entries if e.filename.endswith(".dex")]
            so_files = [{"name": e.filename, "size": e.file_size} for e in entries if e.filename.endswith(".so")]
            abis = sorted({e.filename.split("/")[1] for e in entries if e.filename.startswith("lib/") and e.filename.count("/") >= 2})

        records.append({
            "relativePath": apk.relative_to(root).as_posix(),
            "fileName": apk.name,
            "sizeBytes": apk.stat().st_size,
            "sha256": sha256_file(apk),
            "badging": badging,
            "signing": sig,
            "abis": abis,
            "dexFiles": dex_files,
            "nativeLibs": so_files,
            "zipEntryCount": len(entries),
        })

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(records, indent=2), encoding="utf-8")

    lines = [
        "# APK Inventory Report (Stage 6/7)",
        "",
        "Automated inventory generated by `09_SCRIPTS/generate_inventory.py` from verified staged artifacts in `03_VANADIUM/`.",
        "",
        "| APK | Package ID | Version Name (`versionCode`) | Min / Target / Compile SDK | ABIs | Size (Bytes) | Signing Schemes | Cert SHA-256 (prefix) |",
        "| --- | --- | --- | --- | --- | ---: | --- | --- |",
    ]
    for r in records:
        b = r["badging"]
        s = r["signing"]
        schemes = ", ".join(k for k, v in s["schemes"].items() if v) or "none"
        abis = ", ".join(r["abis"]) if r["abis"] else "none (noarch)"
        cert = (s["certSha256"] or "")[:16] + "..."
        lines.append(
            f"| `{r['fileName']}` | `{b['package']}` | `{b['versionName']}` (`{b['versionCode']}`) | "
            f"`{b['minSdkVersion']}` / `{b['targetSdkVersion']}` / `{b['compileSdkVersion']}` | "
            f"`{abis}` | {r['sizeBytes']:,} | `{schemes}` | `{cert}` |"
        )

    lines += ["", "## Detailed Component Breakdown", ""]
    for r in records:
        b = r["badging"]
        s = r["signing"]
        lines += [
            f"### `{r['fileName']}` (`{b['package']}`)",
            f"- **Staged Path:** `{r['relativePath']}`",
            f"- **SHA-256:** `{r['sha256']}`",
            f"- **Size:** `{r['sizeBytes']:,}` bytes (`{len(r['dexFiles'])}` DEX files, `{len(r['nativeLibs'])}` `.so` files, `{r['zipEntryCount']}` ZIP entries)",
            f"- **SDKs:** `minSdkVersion={b['minSdkVersion']}`, `targetSdkVersion={b['targetSdkVersion']}`, `compileSdkVersion={b['compileSdkVersion']}`",
            f"- **Permissions Declared:** `{len(b['permissions'])}`",
            f"- **Signer:** `{s['signerDN']}` (`{s['keyAlgorithm']}` `{s['keySizeBits']}`-bit), SHA-256 `{s['certSha256']}`",
            "",
        ]
        if r["nativeLibs"]:
            lines.append("- **Embedded Native Libraries:**")
            for so in r["nativeLibs"]:
                lines.append(f"  - `{so['name']}` ({so['size']:,} bytes)")
            lines.append("")

    out_md.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {out_json} and {out_md} ({len(records)} APKs)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
