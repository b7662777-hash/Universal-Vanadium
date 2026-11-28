#!/usr/bin/env python3
"""Find every android.* method that the APK's DEX invokes but that does not exist
in a given platform android.jar.

This is the method-level companion to dex_api_class_scan.py. It finds the exact
class of failure behind "App keeps stopping" on older Android:

    java.lang.NoSuchMethodError: No static method isSdkSandbox()Z in class Landroid/os/Process;

i.e. R8 constant-folded the Build.VERSION guard away because the APK was compiled
with minSdk=34, leaving an unconditional call to an API-34 method.
"""

from __future__ import annotations

import struct
import sys
import zipfile
from pathlib import Path

# ---------------------------------------------------------------- class files
CP_SIZES = {3: 5, 4: 5, 5: 9, 6: 9, 7: 3, 8: 3, 9: 5, 10: 5, 11: 5, 12: 5,
            15: 4, 16: 3, 17: 5, 18: 5, 19: 3, 20: 3}


def class_methods(data: bytes) -> tuple[str, set[str]] | None:
    try:
        if data[:4] != b"\xca\xfe\xba\xbe":
            return None
        cp_count = struct.unpack_from(">H", data, 8)[0]
        off = 10
        utf8: dict[int, str] = {}
        cls_name: dict[int, int] = {}
        i = 1
        while i < cp_count:
            tag = data[off]
            if tag == 1:
                ln = struct.unpack_from(">H", data, off + 1)[0]
                utf8[i] = data[off + 3:off + 3 + ln].decode("utf-8", "replace")
                off += 3 + ln
            elif tag == 7:
                cls_name[i] = struct.unpack_from(">H", data, off + 1)[0]
                off += 3
            elif tag in (8, 16, 19, 20):
                off += 3
            elif tag == 15:
                off += 4
            elif tag in (3, 4, 9, 10, 11, 12, 17, 18):
                off += 5
            elif tag in (5, 6):
                off += 9
                i += 1
            else:
                return None
            i += 1
        this_idx = struct.unpack_from(">H", data, off + 2)[0]  # this_class
        off += 6  # access, this_class, super_class
        ifc = struct.unpack_from(">H", data, off)[0]
        off += 2 + 2 * ifc
        this_name_idx = cls_name.get(this_idx)
        this_name = utf8.get(this_name_idx, "") if this_name_idx else ""

        def skip_members(off: int) -> int:
            n = struct.unpack_from(">H", data, off)[0]
            off += 2
            for _ in range(n):
                off += 6
                ac = struct.unpack_from(">H", data, off)[0]
                off += 2
                for _ in range(ac):
                    ln = struct.unpack_from(">I", data, off + 2)[0]
                    off += 6 + ln
            return off

        off = skip_members(off)  # fields
        mcount = struct.unpack_from(">H", data, off)[0]
        off += 2
        out: set[str] = set()
        for _ in range(mcount):
            acc, name_i, desc_i = struct.unpack_from(">HHH", data, off)
            off += 6
            out.add(f"{utf8.get(name_i, '')}{utf8.get(desc_i, '')}")
            ac = struct.unpack_from(">H", data, off)[0]
            off += 2
            for _ in range(ac):
                ln = struct.unpack_from(">I", data, off + 2)[0]
                off += 6 + ln
        return ("L" + this_name + ";", out)
    except Exception:
        return None


def jar_members(jar: Path) -> set[str]:
    members: set[str] = set()
    with zipfile.ZipFile(jar) as z:
        for n in z.namelist():
            if not n.endswith(".class"):
                continue
            r = class_methods(z.read(n))
            if not r:
                continue
            cls, sigs = r
            for s in sigs:
                members.add(cls + "->" + s)
    return members


# ---------------------------------------------------------------------- dex
def uleb(buf: bytes, off: int) -> tuple[int, int]:
    res = shift = 0
    while True:
        b = buf[off]
        off += 1
        res |= (b & 0x7F) << shift
        if not b & 0x80:
            return res, off
        shift += 7


def dex_strings(buf: bytes) -> list[str]:
    size, off = struct.unpack_from("<II", buf, 0x38)
    out = []
    for i in range(size):
        (d,) = struct.unpack_from("<I", buf, off + i * 4)
        _, p = uleb(buf, d)
        out.append(buf[p:buf.index(b"\x00", p)].decode("utf-8", "replace"))
    return out


def dex_types(buf: bytes, strings: list[str]) -> list[str]:
    size, off = struct.unpack_from("<II", buf, 0x40)
    return [strings[struct.unpack_from("<I", buf, off + i * 4)[0]] for i in range(size)]


def dex_protos(buf: bytes, strings: list[str], types: list[str]) -> list[str]:
    size, off = struct.unpack_from("<II", buf, 0x48)
    out = []
    for i in range(size):
        _shorty, ret, params_off = struct.unpack_from("<III", buf, off + i * 12)
        if params_off == 0:
            params = []
        else:
            (n,) = struct.unpack_from("<I", buf, params_off)
            params = [types[struct.unpack_from("<H", buf, params_off + 4 + j * 2)[0]] for j in range(n)]
        out.append("(" + "".join(params) + ")" + types[ret])
    return out


def dex_methods(buf: bytes) -> set[str]:
    strings = dex_strings(buf)
    types = dex_types(buf, strings)
    protos = dex_protos(buf, strings, types)
    size, off = struct.unpack_from("<II", buf, 0x58)
    out = set()
    for i in range(size):
        cls, proto, name = struct.unpack_from("<HHI", buf, off + i * 8)
        out.add(f"{types[cls]}->{strings[name]}{protos[proto]}")
    return out


def main() -> int:
    apk = Path(sys.argv[1])
    jar = Path(sys.argv[2])
    members = jar_members(jar)
    print(f"android.jar members: {len(members)}")
    missing: set[str] = set()
    with zipfile.ZipFile(apk) as z:
        for n in z.namelist():
            if n.startswith("classes") and n.endswith(".dex"):
                for m in dex_methods(z.read(n)):
                    if m.startswith("Landroid/") and m not in members:
                        missing.add(m)
    print(f"android method refs absent on target: {len(missing)}")
    for m in sorted(missing):
        print("  MISSING " + m)
    return 0


if __name__ == "__main__":
    sys.exit(main())
