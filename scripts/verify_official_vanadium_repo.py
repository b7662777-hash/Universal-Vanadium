#!/usr/bin/env python3
"""Verify and download official Vanadium binaries from apps.grapheneos.org.

Reproduces GrapheneOS AppStore's Signify Ed25519 signature verification on
metadata.1.0.sjson, downloads Brotli-compressed APKs and signature sidecars,
verifies compressed and decompressed SHA-256 digests and sizes, and emits
structured verification evidence.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
from pathlib import Path
import sys
import urllib.request
from typing import Any

import brotli
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

REPO_BASE_URL = "https://apps.grapheneos.org"
# Pinned in GrapheneOS/AppStore app/build.gradle.kts (REPO_PUBLIC_KEY, version 0)
REPO_PUBLIC_KEY_B64 = "RWQtZwEu1br1lMh911L3yPOs97cQb9LOks/ALBbqGl21ul695ocWR/ir"
SIG_SUFFIX_BYTES = 102

DEFAULT_TARGETS = [
    ("app.vanadium.browser", "812709204", "VanadiumBrowser-158.0.8127.92.0-arm64-v8a.apk"),
    ("app.vanadium.browser", "812709208", "VanadiumBrowser-158.0.8127.92.0-x86_64.apk"),
    ("app.vanadium.config", "227", "VanadiumConfig-227.apk"),
    ("app.vanadium.webview", "812709204", "VanadiumWebView-158.0.8127.92.0-arm64-v8a.apk"),
    ("app.vanadium.webview", "812709203", "VanadiumWebView-158.0.8127.92.0-arm64+arm32.apk"),
    ("app.vanadium.webview", "812709209", "VanadiumWebView-158.0.8127.92.0-x86_64.apk"),
]


def verify_signify_sjson(raw: bytes, pub_b64: str = REPO_PUBLIC_KEY_B64) -> dict[str, Any]:
    """Verify Signify Ed25519 signature on metadata.1.0.sjson and return parsed JSON."""
    pub = base64.b64decode(pub_b64)
    if len(pub) != 42 or pub[:2] != b"Ed":
        raise ValueError(f"Unexpected Signify public key format (len={len(pub)})")

    if len(raw) <= SIG_SUFFIX_BYTES or raw[-SIG_SUFFIX_BYTES : -SIG_SUFFIX_BYTES + 1] != b"\n":
        raise ValueError("Invalid metadata.1.0.sjson signature trailer boundary")

    payload = raw[:-SIG_SUFFIX_BYTES]
    sig_line = raw[-SIG_SUFFIX_BYTES + 1 :].decode("ascii").rstrip("\r\n")
    sig = base64.b64decode(sig_line)
    if len(sig) != 74 or sig[:2] != b"Ed":
        raise ValueError(f"Unexpected Signify signature format (len={len(sig)})")

    if pub[2:10] != sig[2:10]:
        raise ValueError(
            f"Signify key ID mismatch: pub={pub[2:10].hex()} sig={sig[2:10].hex()}"
        )

    Ed25519PublicKey.from_public_bytes(pub[10:]).verify(sig[10:], payload)
    parsed = json.loads(payload.decode("utf-8"))
    return {
        "key_id_hex": pub[2:10].hex(),
        "pubkey_ed25519_hex": pub[10:].hex(),
        "payload_bytes": len(payload),
        "payload_sha256": hashlib.sha256(payload).hexdigest(),
        "file_sha256": hashlib.sha256(raw).hexdigest(),
        "time": parsed["time"],
        "time_utc": dt.datetime.fromtimestamp(parsed["time"], dt.timezone.utc).isoformat(),
        "metadata": parsed,
    }


def sha256_file(path: Path) -> tuple[int, str]:
    """Return (byte_size, lowercase_sha256_hex) for a file on disk."""
    h = hashlib.sha256()
    size = 0
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            size += len(chunk)
            h.update(chunk)
    return size, h.hexdigest()


def download_file(url: str, dest: Path, expected_size: int, expected_sha256: str) -> dict[str, Any]:
    """Download URL to dest if missing or mismatched, verifying exact size and SHA-256."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        cur_size, cur_hash = sha256_file(dest)
        if cur_size == expected_size and cur_hash == expected_sha256:
            return {"status": "cached_verified", "url": url, "path": str(dest), "bytes": cur_size, "sha256": cur_hash}

    req = urllib.request.Request(
        url,
        headers={
            "Accept-Encoding": "identity",
            "User-Agent": "UniversalVanadium-RepoVerifier/1.0",
        },
    )
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    h = hashlib.sha256()
    total = 0
    with urllib.request.urlopen(req, timeout=120) as resp, tmp.open("wb") as out:
        while chunk := resp.read(1024 * 1024):
            total += len(chunk)
            h.update(chunk)
            out.write(chunk)
    actual_hash = h.hexdigest()
    if total != expected_size or actual_hash != expected_sha256:
        tmp.unlink(missing_ok=True)
        raise ValueError(
            f"Verification failed for {url}: got {total}B sha256={actual_hash}, "
            f"expected {expected_size}B sha256={expected_sha256}"
        )
    tmp.replace(dest)
    return {"status": "downloaded_verified", "url": url, "path": str(dest), "bytes": total, "sha256": actual_hash}


def verify_and_extract_variant(
    metadata: dict[str, Any],
    pkg_name: str,
    ver_code: str,
    apk_filename: str,
    out_dir: Path,
) -> dict[str, Any]:
    """Download .br, signature sidecars, decompress to APK, and verify against signed metadata."""
    pkg = metadata["packages"][pkg_name]
    var = pkg["variants"][ver_code]
    manifest_pkg = var.get("manifestPackageName", pkg_name)
    base_url = f"{REPO_BASE_URL}/packages/{manifest_pkg}/{ver_code}"

    pkg_dir = out_dir / pkg_name / ver_code
    br_path = pkg_dir / "base.apk.br"
    br_info = download_file(
        f"{base_url}/base.apk.br",
        br_path,
        var["apkBrSizes"][0],
        var["apkBrHashes"][0],
    )

    apk_path = pkg_dir / apk_filename
    expected_apk_size = var["apkSizes"][0]
    expected_apk_hash = var["apkHashes"][0]
    decompressed = False
    if apk_path.exists():
        cur_size, cur_hash = sha256_file(apk_path)
        if cur_size != expected_apk_size or cur_hash != expected_apk_hash:
            apk_path.unlink()

    if not apk_path.exists():
        decompressor = brotli.Decompressor()
        h = hashlib.sha256()
        out_size = 0
        tmp_apk = apk_path.with_suffix(".apk.tmp")
        with br_path.open("rb") as src, tmp_apk.open("wb") as dst:
            while chunk := src.read(1024 * 1024):
                plain = decompressor.process(chunk)
                if plain:
                    out_size += len(plain)
                    h.update(plain)
                    dst.write(plain)
            if not decompressor.is_finished():
                raise ValueError(f"Truncated brotli stream for {pkg_name}/{ver_code}")
        actual_apk_hash = h.hexdigest()
        if out_size != expected_apk_size or actual_apk_hash != expected_apk_hash:
            tmp_apk.unlink(missing_ok=True)
            raise ValueError(
                f"Decompressed APK mismatch for {pkg_name}/{ver_code}: "
                f"got {out_size}B sha256={actual_apk_hash}, expected {expected_apk_size}B sha256={expected_apk_hash}"
            )
        tmp_apk.replace(apk_path)
        decompressed = True

    apk_size, apk_hash = sha256_file(apk_path)
    sidecars: dict[str, Any] = {}
    if var.get("hasV4Signatures") and var.get("v4SignatureSizes") and var.get("v4SignatureHashes"):
        sidecars["v4_idsig"] = download_file(
            f"{base_url}/base.apk.idsig",
            pkg_dir / "base.apk.idsig",
            var["v4SignatureSizes"][0],
            var["v4SignatureHashes"][0],
        )
    if var.get("fsvSignatureSizes") and var.get("fsvSignatureHashes"):
        sidecars["fsverity_sig"] = download_file(
            f"{base_url}/base.apk.0.fsv_sig",
            pkg_dir / "base.apk.0.fsv_sig",
            var["fsvSignatureSizes"][0],
            var["fsvSignatureHashes"][0],
        )

    return {
        "package": pkg_name,
        "manifestPackageName": manifest_pkg,
        "versionCode": int(ver_code),
        "versionName": var["versionName"],
        "minSdk": var["minSdk"],
        "abis": var.get("abis", []),
        "channel": var.get("channel"),
        "expectedCertSha256": pkg.get("signatures", []),
        "brotli": br_info,
        "apk": {
            "path": str(apk_path),
            "bytes": apk_size,
            "sha256": apk_hash,
            "decompressed_now": decompressed,
            "verified_against_signed_metadata": True,
        },
        "sidecars": sidecars,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify & acquire official GrapheneOS Vanadium APKs.")
    parser.add_argument(
        "--sjson",
        type=Path,
        default=Path(r"r:\Vanadium Port\01_FACTORY_METADATA\app_repo\metadata.1.0.sjson"),
        help="Path to local metadata.1.0.sjson (updated with --refresh)",
    )
    parser.add_argument("--refresh", action="store_true", help="Re-download metadata.1.0.sjson before verifying")
    parser.add_argument("--download", action="store_true", help="Download and verify official M158 Vanadium targets")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path(r"r:\Vanadium Port\03_VANADIUM\official_repo"),
        help="Destination directory for official downloaded APKs",
    )
    parser.add_argument("--json-out", type=Path, help="Optional JSON report output path")
    args = parser.parse_args()

    if args.refresh or not args.sjson.exists():
        args.sjson.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(
            f"{REPO_BASE_URL}/metadata.1.0.sjson",
            headers={"Accept-Encoding": "identity", "User-Agent": "UniversalVanadium-RepoVerifier/1.0"},
        )
        with urllib.request.urlopen(req, timeout=60) as r:
            args.sjson.write_bytes(r.read())

    verified = verify_signify_sjson(args.sjson.read_bytes())
    summary: dict[str, Any] = {
        "repo_base_url": REPO_BASE_URL,
        "signify_key_b64": REPO_PUBLIC_KEY_B64,
        "signify_key_id_hex": verified["key_id_hex"],
        "signify_pubkey_ed25519_hex": verified["pubkey_ed25519_hex"],
        "metadata_payload_bytes": verified["payload_bytes"],
        "metadata_payload_sha256": verified["payload_sha256"],
        "metadata_file_sha256": verified["file_sha256"],
        "metadata_time": verified["time"],
        "metadata_time_utc": verified["time_utc"],
        "artifacts": [],
    }

    if args.download:
        for pkg_name, ver_code, apk_filename in DEFAULT_TARGETS:
            result = verify_and_extract_variant(
                verified["metadata"], pkg_name, ver_code, apk_filename, args.out_dir
            )
            summary["artifacts"].append(result)
            print(
                f"OK {pkg_name} ({ver_code} / {result['abis']}) -> {apk_filename} "
                f"[{result['apk']['bytes']} B sha256={result['apk']['sha256']}]"
            )
    else:
        print(
            f"SIGNIFY OK key_id={verified['key_id_hex']} time={verified['time_utc']} "
            f"payload_bytes={verified['payload_bytes']}"
        )

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    return 0


if __name__ == "__main__":
    sys.exit(main())
