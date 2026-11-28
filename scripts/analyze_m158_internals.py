#!/usr/bin/env python3
"""Deep static Stage B analysis of original M158 GitLab prebuilt APKs."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import zipfile

from loguru import logger
logger.disable("androguard")
from androguard.core.dex import DEX

ROOT = Path(r"r:\Vanadium Port")
ORIG = ROOT / "03_VANADIUM/official_m158/original"
WORK = ROOT / "03_VANADIUM/official_m158/working"
OUT = ROOT / "04_APK_ANALYSIS/m158_gitlab"

READELF = r"C:\Android\Sdk\ndk\28.2.13676358\toolchains\llvm\prebuilt\windows-x86_64\bin\llvm-readelf.exe"
STRINGS = r"C:\Android\Sdk\ndk\28.2.13676358\toolchains\llvm\prebuilt\windows-x86_64\bin\llvm-strings.exe"


def run_cmd(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    return res.stdout + res.stderr


def decode_varint(buf: bytes, idx: int) -> tuple[int, int]:
    val = 0
    shift = 0
    while idx < len(buf):
        b = buf[idx]
        idx += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            break
        shift += 7
    return val, idx


def parse_proto_generic(buf: bytes, depth: int = 0) -> list[dict]:
    """Wire-format parser for proto_config.pb2."""
    idx = 0
    items = []
    while idx < len(buf):
        tag, idx = decode_varint(buf, idx)
        field_num = tag >> 3
        wire_type = tag & 7
        if wire_type == 0:
            v, idx = decode_varint(buf, idx)
            items.append({"f": field_num, "t": "varint", "v": v})
        elif wire_type == 2:
            ln, idx = decode_varint(buf, idx)
            raw = buf[idx : idx + ln]
            idx += ln
            # Check printable UTF-8 vs nested submessage
            if raw and all(32 <= c < 127 or c in (9, 10, 13) for c in raw):
                items.append({"f": field_num, "t": "str", "v": raw.decode("utf-8")})
            elif depth < 4 and raw:
                try:
                    sub = parse_proto_generic(raw, depth + 1)
                    if sub:
                        items.append({"f": field_num, "t": "msg", "v": sub})
                        continue
                except Exception:
                    pass
                items.append({"f": field_num, "t": "bytes", "len": len(raw), "hex": raw[:24].hex()})
            else:
                items.append({"f": field_num, "t": "bytes", "len": len(raw)})
        elif wire_type == 5:
            idx += 4
            items.append({"f": field_num, "t": "fixed32"})
        elif wire_type == 1:
            idx += 8
            items.append({"f": field_num, "t": "fixed64"})
        else:
            raise ValueError(f"Unknown wire type {wire_type} at {idx}")
    return items


def analyze_elfs() -> dict:
    tmp_elf = WORK / "_tmp_elf"
    if tmp_elf.exists():
        shutil.rmtree(tmp_elf)
    tmp_elf.mkdir(parents=True, exist_ok=True)
    elf_report = {}

    for apk_name in ["VanadiumBrowser.apk", "VanadiumWebView.apk"]:
        apk_path = ORIG / apk_name
        apk_info = {}
        with zipfile.ZipFile(apk_path) as zf:
            so_entries = [i for i in zf.infolist() if i.filename.endswith(".so")]
            for info in so_entries:
                data = zf.read(info.filename)
                so_sha = hashlib.sha256(data).hexdigest()
                so_out = tmp_elf / f"{apk_name}_{Path(info.filename).name}"
                so_out.write_bytes(data)

                hdr = run_cmd([READELF, "-h", "-l", "-n", "-d", str(so_out)])
                ver = run_cmd([READELF, "--version-info", str(so_out)])
                needed = re.findall(r"Shared library: \[([^\]]+)\]", hdr)
                loads = re.findall(r"LOAD\s+0x[0-9a-f]+\s+0x[0-9a-f]+\s+0x[0-9a-f]+\s+0x[0-9a-f]+\s+0x[0-9a-f]+\s+([RWE ]+)\s+(0x[0-9a-f]+)", hdr)
                vers = re.findall(r"Name:\s*(LIB\S+)", ver)
                has_relro = "GNU_RELRO" in hdr
                has_bind_now = "BIND_NOW" in hdr
                has_pac_bti = "PAC" in hdr or "BTI" in hdr
                jni_exports = []
                url_matches = []
                if Path(info.filename).name in ("libchrome.so", "libwebviewchromium.so"):
                    dynsym = run_cmd([READELF, "--dyn-syms", str(so_out)])
                    jni_exports = re.findall(r"\b(Java_\S+|JNI_OnLoad|NativeChildProcessService_onCreate)\b", dynsym)
                    strs = run_cmd([STRINGS, str(so_out)])
                    patterns = [
                        "vanadium.app",
                        "grapheneos",
                        "app.vanadium",
                        "org.chromium.chrome",
                        "update.googleapis",
                        "connectivitycheck",
                        "ACCESS_LOCAL_NETWORK",
                    ]
                    seen = set()
                    for line in strs.splitlines():
                        for pat in patterns:
                            if pat in line and len(line) < 180 and line not in seen:
                                seen.add(line)
                                url_matches.append(line)

                apk_info[info.filename] = {
                    "size_bytes": len(data),
                    "zip_stored": info.compress_type == 0,
                    "sha256": so_sha,
                    "needed_libs": needed,
                    "load_segments": [{"flags": f.strip(), "align": a} for f, a in loads],
                    "symbol_versions": sorted(set(vers)),
                    "has_relro": has_relro,
                    "has_bind_now": has_bind_now,
                    "has_pac_bti": has_pac_bti,
                    "jni_export_count": len(jni_exports),
                    "jni_sample": jni_exports[:12],
                    "notable_strings": url_matches[:60],
                }
        elf_report[apk_name] = apk_info

    shutil.rmtree(tmp_elf, ignore_errors=True)
    (OUT / "elf/m158_elf_report.json").write_text(json.dumps(elf_report, indent=2), encoding="utf-8")
    return elf_report


def analyze_dex() -> dict:
    dex_summary = {}
    keywords = [
        "ConfigInfo",
        "VanadiumConf",
        "RulesetUpdater",
        "CustomOSApis",
        "CustomOSPermissions",
        "ConnChecksUtil",
        "PermissionUtil",
        "AndroidPermissionDelegateWithRequester",
        "ChildProcessLauncherHelperImpl",
        "LibraryLoader",
        "SplitCompatApplication",
        "WebViewChromiumFactoryProvider",
        "CoarseLocation",
    ]
    important_strings = [
        "app.vanadium.config",
        "app.vanadium.browser",
        "app.vanadium.webview",
        "c6adb8b83c6d4c17d292afde56fd488a51d316ff8f2c11c5410223bff8a7dbb3",
        "update.vanadium.app",
        "dl.vanadium.app",
        "connectivitycheck.grapheneos.network",
        "android.permission.ACCESS_LOCAL_NETWORK",
        "isMemoryDclRestricted",
        "isWebViewDclRestricted",
        "isExecmemBlocked",
        "setCoarse",
        "OTHER_SENSORS",
        "javaless-renderers",
        "unindexed_ruleset",
        "proto_config.pb2",
    ]

    for apk_name in ["VanadiumBrowser.apk", "VanadiumWebView.apk"]:
        apk_path = ORIG / apk_name
        hits_cls = {}
        hits_str = {s: [] for s in important_strings}
        total_classes = 0
        total_methods = 0
        with zipfile.ZipFile(apk_path) as zf:
            for dname in sorted(n for n in zf.namelist() if re.fullmatch(r"classes\d*\.dex", n)):
                d = DEX(zf.read(dname))
                clss = list(d.get_classes())
                total_classes += len(clss)
                for c in clss:
                    cname = c.get_name()
                    ms = list(c.get_methods())
                    total_methods += len(ms)
                    matched_kw = [k for k in keywords if k in cname]
                    if matched_kw or cname.startswith("Lapp/vanadium/"):
                        hits_cls[f"{dname}:{cname}"] = [m.get_name() + m.get_descriptor() for m in ms[:20]]
                    for f in c.get_fields():
                        pass
                    for m in ms:
                        code = m.get_code()
                        if not code:
                            continue
                        for ins in code.get_bc().get_instructions():
                            out = ins.get_output()
                            for s in important_strings:
                                if s in out:
                                    hits_str[s].append(f"{dname}:{cname}->{m.get_name()}")
        dex_summary[apk_name] = {
            "total_classes": total_classes,
            "total_methods": total_methods,
            "matched_classes": hits_cls,
            "string_xrefs": {k: sorted(set(v))[:20] for k, v in hits_str.items()},
        }
    (OUT / "dex/m158_dex_xrefs.json").write_text(json.dumps(dex_summary, indent=2), encoding="utf-8")
    return dex_summary


def parse_manifest_tree(txt_path: Path) -> dict:
    """Parse aapt2 dump xmltree AndroidManifest.xml into structured components."""
    lines = txt_path.read_text(encoding="utf-8", errors="replace").splitlines()
    stats = {
        "activities": [],
        "services": [],
        "receivers": [],
        "providers": [],
        "queries": [],
        "uses_libs": [],
        "features": [],
        "permissions": [],
        "meta_data": [],
    }
    stack: list[tuple[int, dict]] = []
    cur: dict | None = None
    for ln in lines:
        indent = len(ln) - len(ln.lstrip(" "))
        s = ln.strip()
        if s.startswith("E: "):
            tag = s.split()[1]
            while stack and stack[-1][0] >= indent:
                stack.pop()
            node: dict = {"tag": tag, "attrs": {}}
            stack.append((indent, node))
            cur = node
            if tag in ("activity", "activity-alias"):
                stats["activities"].append(node["attrs"])
            elif tag == "service":
                stats["services"].append(node["attrs"])
            elif tag == "receiver":
                stats["receivers"].append(node["attrs"])
            elif tag == "provider":
                stats["providers"].append(node["attrs"])
            elif tag == "uses-feature":
                stats["features"].append(node["attrs"])
            elif tag in ("uses-permission", "uses-permission-sdk-23"):
                stats["permissions"].append(node["attrs"])
            elif tag in ("uses-library", "uses-native-library", "uses-static-library"):
                node["attrs"]["_tag"] = tag
                stats["uses_libs"].append(node["attrs"])
            elif tag == "package" and any(p[1]["tag"] == "queries" for p in stack):
                stats["queries"].append(node["attrs"])
            elif tag == "meta-data" and len(stack) >= 2 and stack[-2][1]["tag"] == "application":
                stats["meta_data"].append(node["attrs"])
        elif s.startswith("A: ") and cur is not None and "=" in s:
            kpart, vpart = s[3:].split("=", 1)
            kname = kpart.split("(")[0].split(":")[-1]
            vclean = vpart.split(" (Raw:")[0].strip('"')
            cur["attrs"][kname] = vclean
    return stats


def main() -> int:
    # 1. Fix SHA256SUMS.txt line endings cleanly to LF
    sums = (ORIG / "SHA256SUMS.txt").read_text(encoding="utf-8")
    with (ORIG / "SHA256SUMS.txt").open("w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(line.rstrip("\r") for line in sums.splitlines()) + "\n")

    # 2. Extract and parse manifests + component inventories
    comp_report = {}
    for stem in ["VanadiumBrowser", "VanadiumWebView", "VanadiumConfig"]:
        mpath = OUT / "manifests" / f"{stem}_AndroidManifest.txt"
        if mpath.exists():
            st = parse_manifest_tree(mpath)
            comp_report[stem] = st
            exp_act = [a.get("name") for a in st["activities"] if a.get("exported") == "true"]
            exp_srv = [s.get("name") for s in st["services"] if s.get("exported") == "true"]
            exp_rcv = [r.get("name") for r in st["receivers"] if r.get("exported") == "true"]
            print(
                f"MANIFEST [{stem}]: perms={len(st['permissions'])} "
                f"act={len(st['activities'])}(exp={len(exp_act)}) "
                f"srv={len(st['services'])}(exp={len(exp_srv)}) "
                f"rcv={len(st['receivers'])}(exp={len(exp_rcv)}) "
                f"prv={len(st['providers'])} queries={[q.get('name') for q in st['queries']]} "
                f"libs={st['uses_libs']}"
            )
            for p in st["providers"]:
                print(f"  provider: name={p.get('name')} auth={p.get('authorities')} exp={p.get('exported')}")
    (OUT / "manifests/component_inventory.json").write_text(json.dumps(comp_report, indent=2), encoding="utf-8")

    # 3. Extract & decode proto_config.pb2 + VanadiumConfig contents
    (OUT / "config").mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ORIG / "VanadiumConfig.apk") as zcfg:
        pb_bytes = zcfg.read("proto_config.pb2")
        (OUT / "config/proto_config.pb2").write_bytes(pb_bytes)
        rulesets = [
            {"name": i.filename, "bytes": i.file_size, "sha256": hashlib.sha256(zcfg.read(i.filename)).hexdigest()}
            for i in zcfg.infolist()
            if "ruleset" in i.filename
        ]
        (OUT / "config/rulesets.json").write_text(json.dumps(rulesets, indent=2), encoding="utf-8")
    pb_tree = parse_proto_generic(pb_bytes)
    (OUT / "config/proto_config_decoded.json").write_text(json.dumps(pb_tree, indent=2), encoding="utf-8")
    print(f"\nproto_config.pb2: {len(pb_bytes)} B sha256={hashlib.sha256(pb_bytes).hexdigest()} items={len(pb_tree)}, rulesets={len(rulesets)}")

    # 4. Analyze ELFs
    elf_rep = analyze_elfs()
    for apk, libs in elf_rep.items():
        print(f"\nELF SUMMARY [{apk}]: {len(libs)} .so files")
        for lib_name, info in libs.items():
            print(
                f"  {lib_name}: {info['size_bytes']} B stored={info['zip_stored']} "
                f"relro={info['has_relro']} bind_now={info['has_bind_now']} pac_bti={info['has_pac_bti']} "
                f"aligns={[x['align'] for x in info['load_segments']]} vers={info['symbol_versions']} "
                f"jni={info['jni_export_count']} sha256={info['sha256'][:16]}..."
            )

    # 5. Analyze DEX cross-references
    dex_rep = analyze_dex()
    for apk, info in dex_rep.items():
        print(f"\nDEX SUMMARY [{apk}]: classes={info['total_classes']} methods={info['total_methods']}")
        for k, v in info["string_xrefs"].items():
            if v:
                print(f"  STR {k}: {v}")
        print(f"  app/vanadium & target classes ({len(info['matched_classes'])}):")
        for cn in sorted(info["matched_classes"]):
            print(f"    {cn}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
