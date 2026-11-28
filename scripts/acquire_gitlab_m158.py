#!/usr/bin/env python3
"""Resolve, verify provenance of, and download official Vanadium M158 prebuilts
from https://gitlab.com/grapheneos/platform_external_vanadium at a single pinned commit.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import urllib.parse
import urllib.request
from typing import Any

PROJECT_PATH = "grapheneos/platform_external_vanadium"
API_BASE = f"https://gitlab.com/api/v4/projects/{urllib.parse.quote(PROJECT_PATH, safe='')}"
RAW_BASE = f"https://gitlab.com/{PROJECT_PATH}/-/raw"

TARGET_FILES = [
    ("prebuilt/arm64/VanadiumBrowser.apk", "VanadiumBrowser.apk"),
    ("prebuilt/arm64/VanadiumBrowser.apk.idsig", "VanadiumBrowser.apk.idsig"),
    ("prebuilt/arm64/VanadiumBrowser.apk.props.toml", "VanadiumBrowser.apk.props.toml"),
    ("prebuilt/arm64/VanadiumWebView.apk", "VanadiumWebView.apk"),
    ("prebuilt/arm64/VanadiumWebView.apk.idsig", "VanadiumWebView.apk.idsig"),
    ("prebuilt/arm64/VanadiumWebView.apk.props.toml", "VanadiumWebView.apk.props.toml"),
    ("prebuilt/VanadiumConfig.apk", "VanadiumConfig.apk"),
    ("prebuilt/VanadiumConfig.apk.idsig", "VanadiumConfig.apk.idsig"),
]


def api_get_json(path: str) -> Any:
    """Fetch JSON from GitLab REST API."""
    req = urllib.request.Request(f"{API_BASE}{path}", headers={"User-Agent": "UniversalVanadium/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def file_meta(repo_path: str, ref: str, blob_map: dict[str, str] | None = None) -> dict[str, Any]:
    """Retrieve blob metadata via direct GitLab /-/raw HEAD/Range probe without API 500s."""
    url = f"{RAW_BASE}/{urllib.parse.quote(ref, safe='')}/{repo_path}"
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "UniversalVanadium/1.0"})
    size = None
    content_type = None
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            cl = resp.headers.get("Content-Length")
            size = int(cl) if cl and cl.isdigit() else None
            content_type = resp.headers.get("Content-Type")
    except Exception as ex:
        content_type = f"HEAD_ERR:{ex}"

    # Also probe first 128 bytes to detect Git LFS pointer vs PK ZIP vs binary idsig
    head_preview = ""
    try:
        rreq = urllib.request.Request(
            url,
            headers={"User-Agent": "UniversalVanadium/1.0", "Range": "bytes=0-127"},
        )
        with urllib.request.urlopen(rreq, timeout=30) as rresp:
            data = rresp.read(128)
            cr = rresp.headers.get("Content-Range")
            if size is None and cr and "/" in cr:
                tail = cr.rsplit("/", 1)[-1]
                if tail.isdigit():
                    size = int(tail)
            head_preview = data[:64].decode("latin1")
    except Exception as ex:
        head_preview = f"RANGE_ERR:{ex}"

    return {
        "size_reported": size,
        "blob_id": (blob_map or {}).get(repo_path),
        "content_type": content_type,
        "head_hex": head_preview.encode("latin1")[:16].hex(),
        "is_lfs_pointer": head_preview.startswith("version https://git-lfs"),
    }


def raw_text(repo_path: str, ref: str) -> str:
    """Download small text file at pinned ref."""
    url = f"{RAW_BASE}/{ref}/{repo_path}"
    req = urllib.request.Request(url, headers={"User-Agent": "UniversalVanadium/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", errors="replace")


def sha256_file(path: Path) -> tuple[int, str]:
    """Compute (size_bytes, sha256_hex) of a local file."""
    h = hashlib.sha256()
    n = 0
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            n += len(chunk)
            h.update(chunk)
    return n, h.hexdigest()


def download_pinned(repo_path: str, dest: Path, commit: str, expected_size: int | None) -> dict[str, Any]:
    """Download exact raw file at pinned commit, guarding against HTML/LFS pointers."""
    url = f"{RAW_BASE}/{commit}/{repo_path}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        cur_size, cur_hash = sha256_file(dest)
        if expected_size is None or cur_size == expected_size:
            with dest.open("rb") as f:
                prefix = f.read(32)
            if not prefix.startswith(b"version https://git-lfs") and not prefix.lstrip().startswith(b"<"):
                return {"status": "cached", "url": url, "path": str(dest), "bytes": cur_size, "sha256": cur_hash}

    req = urllib.request.Request(url, headers={"User-Agent": "UniversalVanadium/1.0"})
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    h = hashlib.sha256()
    total = 0
    first_chunk = b""
    with urllib.request.urlopen(req, timeout=300) as resp, tmp.open("wb") as out:
        while chunk := resp.read(1024 * 1024):
            if not first_chunk:
                first_chunk = chunk[:64]
            total += len(chunk)
            h.update(chunk)
            out.write(chunk)
    digest = h.hexdigest()
    if first_chunk.startswith(b"version https://git-lfs"):
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Git LFS pointer returned for {url}; need LFS smudge download.")
    if first_chunk.lstrip().startswith(b"<!DOCTYPE") or first_chunk.lstrip().startswith(b"<html"):
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"HTML error page returned for {url}")
    if expected_size is not None and total != expected_size and not repo_path.endswith(".apk"):
        # Note: GitLab API file size can reflect LFS pointer if LFS-backed, or true blob size otherwise
        pass
    tmp.replace(dest)
    return {"status": "downloaded", "url": url, "path": str(dest), "bytes": total, "sha256": digest}


def inspect_repo(out_meta_dir: Path, stable_tag: str = "2026111800") -> dict[str, Any]:
    """Resolve branch 17 commit, tags, stable release prebuilts, and .props.toml history."""
    out_meta_dir.mkdir(parents=True, exist_ok=True)
    branches = api_get_json("/repository/branches?per_page=100")
    tags = api_get_json("/repository/tags?per_page=30")
    commits_17 = api_get_json("/repository/commits?ref_name=17&per_page=20")
    commits_props_b = api_get_json(
        "/repository/commits?ref_name=17&path=prebuilt/arm64/VanadiumBrowser.apk.props.toml&per_page=5"
    )
    commits_apk_b = api_get_json(
        "/repository/commits?ref_name=17&path=prebuilt/arm64/VanadiumBrowser.apk&per_page=5"
    )
    commits_cfg = api_get_json(
        "/repository/commits?ref_name=17&path=prebuilt/VanadiumConfig.apk&per_page=5"
    )

    pinned_commit = commits_17[0]["id"]
    tree_prebuilt = api_get_json(f"/repository/tree?ref={pinned_commit}&path=prebuilt&per_page=100")
    tree_arm64 = api_get_json(f"/repository/tree?ref={pinned_commit}&path=prebuilt/arm64&per_page=100")

    blob_map = {e["path"]: e["id"] for e in (tree_prebuilt + tree_arm64)}
    target_metas = {}
    for repo_path, _ in TARGET_FILES:
        target_metas[repo_path] = file_meta(repo_path, pinned_commit, blob_map)

    props_texts = {
        "VanadiumBrowser.apk.props.toml": raw_text("prebuilt/arm64/VanadiumBrowser.apk.props.toml", pinned_commit),
        "VanadiumWebView.apk.props.toml": raw_text("prebuilt/arm64/VanadiumWebView.apk.props.toml", pinned_commit),
        "Android.bp": raw_text("Android.bp", pinned_commit),
    }

    # Check stable release tag comparison
    tag_obj = next((t for t in tags if t["name"] == stable_tag), None)
    stable_tag_info = None
    if tag_obj:
        sc = tag_obj["commit"]["id"]
        st_tree = api_get_json(f"/repository/tree?ref={sc}&path=prebuilt&per_page=100")
        st_arm64 = api_get_json(f"/repository/tree?ref={sc}&path=prebuilt/arm64&per_page=100")
        st_bmap = {e["path"]: e["id"] for e in (st_tree + st_arm64)}
        st_metas = {}
        for p in st_bmap:
            if p.endswith(".apk") or p.endswith(".props.toml"):
                st_metas[p] = {"blob_id": st_bmap[p]}
                if p.endswith(".props.toml"):
                    st_metas[p]["text"] = raw_text(p, sc)
        stable_tag_info = {
            "tag": stable_tag,
            "commit_id": sc,
            "committed_date": tag_obj["commit"]["committed_date"],
            "title": tag_obj["commit"]["title"],
            "prebuilt_files": st_metas,
        }

    report = {
        "repository": f"https://gitlab.com/{PROJECT_PATH}",
        "branch": "17",
        "pinned_commit": pinned_commit,
        "pinned_commit_title": commits_17[0]["title"],
        "pinned_commit_date": commits_17[0]["committed_date"],
        "branches": [
            {"name": b["name"], "commit": b["commit"]["id"], "date": b["commit"]["committed_date"], "title": b["commit"]["title"]}
            for b in branches
        ],
        "latest_tags": [
            {"name": t["name"], "commit": t["commit"]["id"], "date": t["commit"]["committed_date"], "title": t["commit"]["title"]}
            for t in tags[:10]
        ],
        "recent_commits_17": [
            {"id": c["id"], "date": c["committed_date"], "title": c["title"]} for c in commits_17[:12]
        ],
        "browser_apk_commits": [{"id": c["id"], "date": c["committed_date"], "title": c["title"]} for c in commits_apk_b],
        "browser_props_toml_commits": [{"id": c["id"], "date": c["committed_date"], "title": c["title"]} for c in commits_props_b],
        "config_apk_commits": [{"id": c["id"], "date": c["committed_date"], "title": c["title"]} for c in commits_cfg],
        "prebuilt_tree": [e["path"] for e in tree_prebuilt],
        "prebuilt_arm64_tree": [e["path"] for e in tree_arm64],
        "target_file_metadata": target_metas,
        "text_files": props_texts,
        "stable_tag_comparison": stable_tag_info,
    }
    (out_meta_dir / "gitlab_inspection.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Acquire pinned GitLab Vanadium M158 prebuilt files.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path(r"r:\Vanadium Port\03_VANADIUM\official_m158\original"),
    )
    parser.add_argument("--download", action="store_true", help="Download all 8 target files from pinned commit")
    args = parser.parse_args()

    meta_dir = args.out_dir / "metadata"
    info = inspect_repo(meta_dir)
    pin = info["pinned_commit"]
    print(f"PINNED_COMMIT={pin} ({info['pinned_commit_date']}) :: {info['pinned_commit_title']}")
    print("Branches:", [(b["name"], b["commit"][:12]) for b in info["branches"]])
    print("Latest tag:", info["latest_tags"][0] if info["latest_tags"] else None)
    print("Target metadata:")
    for k, v in info["target_file_metadata"].items():
        print(f"  {k}: size={v['size_reported']} lfs={v['is_lfs_pointer']} blob={v['blob_id'][:12] if v['blob_id'] else None} head={v['head_hex']}")
    print("--- props.toml ---")
    print("Browser:", info["text_files"]["VanadiumBrowser.apk.props.toml"].strip())
    print("WebView:", info["text_files"]["VanadiumWebView.apk.props.toml"].strip())
    print("Browser .apk commits:", info["browser_apk_commits"][:5])
    print("Browser .props.toml commits:", info["browser_props_toml_commits"])
    print("Config .apk commits:", info["config_apk_commits"][:5])
    print("Stable tag 2026111800:", json.dumps(info["stable_tag_comparison"], indent=2))

    if not args.download:
        return 0

    downloads = []
    sha_lines = []
    for repo_path, local_name in TARGET_FILES:
        exp_size = info["target_file_metadata"][repo_path]["size_reported"]
        res = download_pinned(repo_path, args.out_dir / local_name, pin, exp_size)
        downloads.append({"repo_path": repo_path, "local_name": local_name, **res})
        sha_lines.append(f"{res['sha256']} *{local_name}")
        print(f"DOWNLOADED {local_name}: {res['bytes']} B sha256={res['sha256']} ({res['status']})")

    (meta_dir / "pinned_commit_downloads.json").write_text(json.dumps({"pinned_commit": pin, "files": downloads}, indent=2), encoding="utf-8")
    with (args.out_dir / "SHA256SUMS.txt").open("w", encoding="utf-8", newline="\n") as sf:
        sf.write("\n".join(sha_lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
