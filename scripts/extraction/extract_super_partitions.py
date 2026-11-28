#!/usr/bin/env python3
"""Inspect Android sparse+LP super partitions inside a GrapheneOS install ZIP and
selectively extract requested logical partition images without modifying the donor archive.
"""

from __future__ import annotations

import argparse
import json
import os
import struct
import sys
import zipfile
from pathlib import Path
from typing import Dict, List, Tuple

SPARSE_MAGIC = 0xED26FF3A
CHUNK_RAW = 0xCAC1
CHUNK_FILL = 0xCAC2
CHUNK_DONT_CARE = 0xCAC3
CHUNK_CRC32 = 0xCAC4

LP_GEOM_MAGIC = 0x616C4467
LP_META_MAGIC = 0x414C5030


def find_super_members(z: zipfile.ZipFile) -> List[str]:
    """Return sorted super_N.img (or super.img) zip member names."""
    members = []
    for name in z.namelist():
        base = os.path.basename(name)
        if base == "super.img" or (base.startswith("super_") and base.endswith(".img")):
            members.append(name)

    def sort_key(n: str) -> Tuple[int, str]:
        base = os.path.basename(n)
        if base == "super.img":
            return (0, base)
        stem = base.removeprefix("super_").removesuffix(".img")
        return (int(stem) if stem.isdigit() else 9999, base)

    return sorted(members, key=sort_key)


def scan_sparse_member(z: zipfile.ZipFile, member: str) -> Dict:
    """Parse Android sparse header and chunk summary without writing output."""
    with z.open(member) as f:
        hdr = f.read(28)
        if len(hdr) < 28:
            raise ValueError(f"{member}: truncated sparse header")
        magic, maj, minv, fhdr_sz, chdr_sz, blk_sz, tot_blks, tot_chunks, crc = struct.unpack(
            "<IHHHHIIII", hdr
        )
        if magic != SPARSE_MAGIC:
            raise ValueError(f"{member}: bad sparse magic 0x{magic:08x}")
        if fhdr_sz > 28:
            f.read(fhdr_sz - 28)

        pos = 0
        chunks = []
        for _ in range(tot_chunks):
            ch = f.read(12)
            ctype, resv, cblks, csz = struct.unpack("<HHII", ch)
            if chdr_sz > 12:
                f.read(chdr_sz - 12)
            dsz = csz - chdr_sz
            fill_val = None
            if ctype == CHUNK_RAW:
                rem = dsz
                while rem > 0:
                    buf = f.read(min(rem, 1024 * 1024))
                    if not buf:
                        raise EOFError(f"{member}: unexpected EOF in RAW chunk")
                    rem -= len(buf)
            elif ctype == CHUNK_FILL:
                fill_val = f.read(4)
                if dsz > 4:
                    f.read(dsz - 4)
            elif ctype == CHUNK_CRC32:
                f.read(dsz)
            elif ctype == CHUNK_DONT_CARE:
                if dsz > 0:
                    f.read(dsz)
            else:
                raise ValueError(f"{member}: unknown chunk type 0x{ctype:04x}")
            chunks.append((ctype, pos, cblks, fill_val))
            pos += cblks

    return {
        "member": member,
        "blk_sz": blk_sz,
        "tot_blks": tot_blks,
        "chunks": chunks,
    }


def read_sparse_blocks(z: zipfile.ZipFile, member: str, target_blocks: set[int]) -> Dict[int, bytes]:
    """Read specific 4KiB block indices from one sparse zip member."""
    res: Dict[int, bytes] = {}
    if not target_blocks:
        return res
    with z.open(member) as f:
        hdr = f.read(28)
        magic, _, _, fhdr_sz, chdr_sz, blk_sz, _, tot_chunks, _ = struct.unpack("<IHHHHIIII", hdr)
        if magic != SPARSE_MAGIC:
            raise ValueError(f"{member}: invalid sparse magic")
        if fhdr_sz > 28:
            f.read(fhdr_sz - 28)

        pos = 0
        for _ in range(tot_chunks):
            ctype, _, cblks, csz = struct.unpack("<HHII", f.read(12))
            if chdr_sz > 12:
                f.read(chdr_sz - 12)
            dsz = csz - chdr_sz
            if ctype == CHUNK_RAW:
                if any(pos <= b < pos + cblks for b in target_blocks):
                    for bi in range(cblks):
                        data = f.read(blk_sz)
                        if (pos + bi) in target_blocks:
                            res[pos + bi] = data
                else:
                    rem = dsz
                    while rem > 0:
                        buf = f.read(min(rem, 1024 * 1024))
                        if not buf:
                            break
                        rem -= len(buf)
            elif ctype == CHUNK_FILL:
                fill = f.read(4)
                if dsz > 4:
                    f.read(dsz - 4)
                for b in target_blocks:
                    if pos <= b < pos + cblks:
                        res[b] = fill * (blk_sz // 4)
            elif ctype == CHUNK_CRC32:
                f.read(dsz)
            elif ctype == CHUNK_DONT_CARE:
                if dsz > 0:
                    f.read(dsz)
            pos += cblks
    return res


def parse_lp_metadata(z: zipfile.ZipFile, first_member: str) -> Tuple[int, List[Dict]]:
    """Parse Android LP v10 geometry and partition table from super_1.img."""
    blks = read_sparse_blocks(z, first_member, set(range(0, 12)))
    geom = blks[1]
    g_magic, g_struct_sz = struct.unpack("<II", geom[:8])
    if g_magic != LP_GEOM_MAGIC:
        raise ValueError(f"Bad LP geometry magic: 0x{g_magic:08x}")
    meta_max_sz, meta_slot_cnt, lba_sz = struct.unpack("<III", geom[40:52])

    meta_blks = max(1, min(8, (meta_max_sz + lba_sz - 1) // lba_sz))
    meta = b"".join(blks[i] for i in range(3, 3 + meta_blks) if i in blks)
    m_magic, maj, minv = struct.unpack("<IHH", meta[:8])
    if m_magic != LP_META_MAGIC:
        raise ValueError(f"Bad LP metadata magic: 0x{m_magic:08x}")

    hdr_sz = struct.unpack("<I", meta[8:12])[0]
    p_off, p_cnt, p_esize = struct.unpack("<III", meta[80:92])
    e_off, e_cnt, e_esize = struct.unpack("<III", meta[92:104])

    tbase = hdr_sz
    extents = []
    for i in range(e_cnt):
        rec = meta[tbase + e_off + i * e_esize : tbase + e_off + (i + 1) * e_esize]
        num_sectors, target_type, target_data, target_src = struct.unpack("<QIQI", rec[:24])
        extents.append({
            "num_sectors": num_sectors,
            "target_type": target_type,
            "target_data": target_data,
            "target_source": target_src,
        })

    parts = []
    for i in range(p_cnt):
        rec = meta[tbase + p_off + i * p_esize : tbase + p_off + (i + 1) * p_esize]
        name = rec[:36].split(b"\x00", 1)[0].decode("ascii", "replace")
        attrs, first_ext, num_ext, grp_idx = struct.unpack("<IIII", rec[36:52])
        part_exts = extents[first_ext : first_ext + num_ext]
        total_sectors = sum(e["num_sectors"] for e in part_exts)
        parts.append({
            "name": name,
            "attrs": attrs,
            "group_index": grp_idx,
            "total_sectors": total_sectors,
            "size_bytes": total_sectors * 512,
            "extents": part_exts,
        })

    return lba_sz, parts


def detect_fs_magic(buf: bytes) -> str:
    if len(buf) >= 0x440:
        if buf[0x400:0x404] == b"\xe2\xe1\xf5\xe0":
            return "erofs"
        if buf[0x438:0x43A] == b"\x53\xef":
            return "ext4"
    return "unknown"


def extract_partitions(
    z: zipfile.ZipFile,
    members: List[str],
    parts: List[Dict],
    wanted: List[str],
    out_dir: Path,
    dry_run: bool,
) -> None:
    """Extract only requested logical partitions directly by block-extent mapping."""
    part_map = {p["name"]: p for p in parts}
    for name in wanted:
        if name not in part_map:
            raise KeyError(f"Requested partition '{name}' not found in LP metadata")
        if part_map[name]["size_bytes"] == 0:
            raise ValueError(f"Requested partition '{name}' is empty (0 bytes)")

    # Build block ranges in super space -> (output_file, offset_in_partition)
    targets = []
    for name in wanted:
        p = part_map[name]
        if len(p["extents"]) != 1:
            raise NotImplementedError(f"Partition '{name}' has {len(p['extents'])} extents")
        ext = p["extents"][0]
        start_byte = ext["target_data"] * 512
        size_bytes = ext["num_sectors"] * 512
        if start_byte % 4096 != 0 or size_bytes % 4096 != 0:
            raise ValueError(f"Partition '{name}' not 4KiB aligned")
        start_blk = start_byte // 4096
        num_blks = size_bytes // 4096
        targets.append({
            "name": name,
            "start_blk": start_blk,
            "end_blk": start_blk + num_blks,
            "size_bytes": size_bytes,
            "out_path": out_dir / f"{name}.img",
        })

    if dry_run:
        for t in targets:
            print(
                f"[DRY-RUN] Would extract {t['name']} "
                f"({t['size_bytes']} bytes, blocks [{t['start_blk']}, {t['end_blk']})) "
                f"-> {t['out_path']}"
            )
        return

    out_dir.mkdir(parents=True, exist_ok=True)
    handles = {}
    try:
        for t in targets:
            fh = open(t["out_path"], "wb")
            fh.truncate(t["size_bytes"])
            handles[t["name"]] = (fh, t)

        for member in members:
            with z.open(member) as f:
                hdr = f.read(28)
                magic, _, _, fhdr_sz, chdr_sz, blk_sz, _, tot_chunks, _ = struct.unpack(
                    "<IHHHHIIII", hdr
                )
                if magic != SPARSE_MAGIC:
                    raise ValueError(f"{member}: bad sparse magic")
                if fhdr_sz > 28:
                    f.read(fhdr_sz - 28)

                pos = 0
                for _ in range(tot_chunks):
                    ctype, _, cblks, csz = struct.unpack("<HHII", f.read(12))
                    if chdr_sz > 12:
                        f.read(chdr_sz - 12)
                    dsz = csz - chdr_sz
                    c_end = pos + cblks

                    overlaps = [
                        (fh, t)
                        for fh, t in handles.values()
                        if pos < t["end_blk"] and c_end > t["start_blk"]
                    ]

                    if ctype == CHUNK_RAW:
                        if not overlaps:
                            rem = dsz
                            while rem > 0:
                                buf = f.read(min(rem, 4 * 1024 * 1024))
                                if not buf:
                                    break
                                rem -= len(buf)
                        else:
                            # Stream block-by-block in chunks up to 4 MiB
                            blk_cursor = pos
                            rem_blks = cblks
                            while rem_blks > 0:
                                take = min(rem_blks, 1024)
                                buf = f.read(take * blk_sz)
                                slice_end = blk_cursor + take
                                for fh, t in overlaps:
                                    ov_s = max(blk_cursor, t["start_blk"])
                                    ov_e = min(slice_end, t["end_blk"])
                                    if ov_s < ov_e:
                                        src_off = (ov_s - blk_cursor) * blk_sz
                                        src_len = (ov_e - ov_s) * blk_sz
                                        dst_off = (ov_s - t["start_blk"]) * blk_sz
                                        fh.seek(dst_off)
                                        fh.write(buf[src_off : src_off + src_len])
                                blk_cursor += take
                                rem_blks -= take
                    elif ctype == CHUNK_FILL:
                        fill = f.read(4)
                        if dsz > 4:
                            f.read(dsz - 4)
                        if overlaps:
                            block_pat = fill * (blk_sz // 4)
                            for fh, t in overlaps:
                                ov_s = max(pos, t["start_blk"])
                                ov_e = min(c_end, t["end_blk"])
                                if ov_s < ov_e:
                                    fh.seek((ov_s - t["start_blk"]) * blk_sz)
                                    n = ov_e - ov_s
                                    chunk_buf = block_pat * min(n, 1024)
                                    left = n
                                    while left > 0:
                                        w = min(left, 1024)
                                        fh.write(chunk_buf if w == 1024 else block_pat * w)
                                        left -= w
                    elif ctype == CHUNK_CRC32:
                        f.read(dsz)
                    elif ctype == CHUNK_DONT_CARE:
                        if dsz > 0:
                            f.read(dsz)
                    pos = c_end
            print(f"Processed {member}", file=sys.stderr)
    finally:
        for fh, _ in handles.values():
            fh.close()

    for t in targets:
        print(f"Extracted {t['name']} -> {t['out_path']} ({t['size_bytes']} bytes)")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--archive", required=True, help="Path to GrapheneOS install ZIP")
    ap.add_argument("--inspect-only", action="store_true", help="Print LP partition table only")
    ap.add_argument("--json", action="store_true", help="Emit JSON output with --inspect-only")
    ap.add_argument("--partitions", default="system_a,system_ext_a,product_a", help="Comma-separated partition names")
    ap.add_argument("--out-dir", help="Destination directory for extracted .img files")
    ap.add_argument("--dry-run", action="store_true", help="Show actions without writing files")
    args = ap.parse_args()

    archive = Path(args.archive)
    if not archive.is_file():
        print(f"ERROR: Archive not found: {archive}", file=sys.stderr)
        return 1

    with zipfile.ZipFile(archive, "r") as z:
        members = find_super_members(z)
        if not members:
            print("ERROR: No super*.img entries found inside ZIP.", file=sys.stderr)
            return 1

        lba_sz, parts = parse_lp_metadata(z, members[0])

        if args.inspect_only:
            needed = set()
            for p in parts:
                if p["extents"]:
                    b = (p["extents"][0]["target_data"] * 512) // 4096
                    needed.add(b)
                    needed.add(b + 1)
            blk_data: Dict[int, bytes] = {}
            for m in members:
                blk_data.update(read_sparse_blocks(z, m, needed))
            for p in parts:
                if p["extents"]:
                    b = (p["extents"][0]["target_data"] * 512) // 4096
                    p["filesystem"] = detect_fs_magic(blk_data.get(b, b"") + blk_data.get(b + 1, b""))
                else:
                    p["filesystem"] = "empty"

            if args.json:
                print(json.dumps({"lba_size": lba_sz, "super_members": members, "partitions": parts}, indent=2))
            else:
                print(f"Super members: {len(members)} ({members[0]} .. {members[-1]})")
                print(f"LP LBA size: {lba_sz} bytes")
                print(f"{'Partition':22s} {'SizeMiB':>10s} {'Bytes':>14s} {'FS':>8s}  Extents")
                for p in parts:
                    mb = p["size_bytes"] / (1024 * 1024)
                    exts = ", ".join(
                        f"sec={e['target_data']}+{e['num_sectors']}" for e in p["extents"]
                    ) or "-"
                    print(f"{p['name']:22s} {mb:10.2f} {p['size_bytes']:14d} {p['filesystem']:>8s}  {exts}")
            return 0

        if not args.out_dir:
            print("ERROR: --out-dir is required unless --inspect-only is specified.", file=sys.stderr)
            return 2

        wanted = [x.strip() for x in args.partitions.split(",") if x.strip()]
        extract_partitions(z, members, parts, wanted, Path(args.out_dir), args.dry_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
