#!/usr/bin/env python3
"""List android/* class descriptors referenced by a DEX set that are absent from
a given platform android.jar.

Purpose: find NoClassDefFoundError hazards for a target API level. If the browser
DEX references an android.* class that does not exist on the device's platform,
the instruction that resolves it throws LinkageError (NoClassDefFoundError).
"""

from __future__ import annotations

import struct
import sys
import zipfile
from pathlib import Path


def uleb128(buf: bytes, off: int) -> tuple[int, int]:
    result = 0
    shift = 0
    while True:
        b = buf[off]
        off += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            return result, off
        shift += 7


def dex_types(buf: bytes) -> set[str]:
    string_ids_size, string_ids_off, type_ids_size, type_ids_off = struct.unpack_from("<IIII", buf, 0x38)
    out: set[str] = set()
    for i in range(type_ids_size):
        (str_idx,) = struct.unpack_from("<I", buf, type_ids_off + i * 4)
        (data_off,) = struct.unpack_from("<I", buf, string_ids_off + str_idx * 4)
        _, p = uleb128(buf, data_off)
        end = buf.index(b"\x00", p)
        out.add(buf[p:end].decode("utf-8", errors="replace"))
    return out


def jar_classes(jar: Path) -> set[str]:
    out: set[str] = set()
    with zipfile.ZipFile(jar) as z:
        for n in z.namelist():
            if n.endswith(".class"):
                out.add("L" + n[:-6] + ";")
    return out


def main() -> int:
    apk = Path(sys.argv[1])
    jar = Path(sys.argv[2])
    refs: set[str] = set()
    with zipfile.ZipFile(apk) as z:
        for n in z.namelist():
            if n.startswith("classes") and n.endswith(".dex"):
                refs |= dex_types(z.read(n))
    avail = jar_classes(jar)
    android_refs = {d for d in refs if d.startswith("Landroid/")}
    missing = sorted(d for d in android_refs if d not in avail)
    print(f"android.jar      : {jar}")
    print(f"dex android refs : {len(android_refs)}")
    print(f"absent on target : {len(missing)}")
    for d in missing:
        print("  MISSING " + d)
    return 0


if __name__ == "__main__":
    sys.exit(main())
