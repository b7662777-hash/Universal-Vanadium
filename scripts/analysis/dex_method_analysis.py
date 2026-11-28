#!/usr/bin/env python3
"""Analyze DEX method_ids tables to determine cross-DEX reference growth.

Answers: does moving a method DEFINITION to classes2.dex reduce classes.dex
method_ids, given that classes.dex call sites still reference it?
"""
from __future__ import annotations

import pathlib
import struct
import sys
import zipfile

APK = pathlib.Path(r"R:\Vanadium Port\03_VANADIUM\official_m158\original\VanadiumBrowser.apk")


def read_uleb(data: bytes, off: int) -> tuple[int, int]:
    result = 0
    shift = 0
    while True:
        b = data[off]
        off += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            break
        shift += 7
    return result, off


def parse_dex(data: bytes) -> dict:
    string_ids_size = struct.unpack_from("<I", data, 56)[0]
    string_ids_off = struct.unpack_from("<I", data, 60)[0]
    type_ids_size = struct.unpack_from("<I", data, 64)[0]
    type_ids_off = struct.unpack_from("<I", data, 68)[0]
    proto_ids_size = struct.unpack_from("<I", data, 72)[0]
    field_ids_size = struct.unpack_from("<I", data, 80)[0]
    method_ids_size = struct.unpack_from("<I", data, 88)[0]
    method_ids_off = struct.unpack_from("<I", data, 92)[0]
    class_defs_size = struct.unpack_from("<I", data, 96)[0]
    class_defs_off = struct.unpack_from("<I", data, 100)[0]

    strings: list[str] = []
    for i in range(string_ids_size):
        off = struct.unpack_from("<I", data, string_ids_off + i * 4)[0]
        _, p = read_uleb(data, off)
        end = data.index(b"\x00", p)
        strings.append(data[p:end].decode("utf-8", "replace"))

    types: list[str] = []
    for i in range(type_ids_size):
        idx = struct.unpack_from("<I", data, type_ids_off + i * 4)[0]
        types.append(strings[idx])

    methods: list[tuple[str, str]] = []
    for i in range(method_ids_size):
        cls_idx, _proto_idx, name_idx = struct.unpack_from("<HHI", data, method_ids_off + i * 8)
        methods.append((types[cls_idx], strings[name_idx]))

    classes: list[str] = []
    for i in range(class_defs_size):
        cls_idx = struct.unpack_from("<I", data, class_defs_off + i * 32)[0]
        classes.append(types[cls_idx])

    return {
        "strings": string_ids_size,
        "types": type_ids_size,
        "protos": proto_ids_size,
        "fields": field_ids_size,
        "methods": method_ids_size,
        "classes": class_defs_size,
        "method_list": methods,
        "class_list": classes,
    }


def main() -> int:
    if not APK.exists():
        print("APK missing:", APK)
        return 1
    z = zipfile.ZipFile(APK)
    targets = ["Lt63;", "Ljpe;", "Lnrh;"]
    for name in ["classes.dex", "classes2.dex"]:
        info = parse_dex(z.read(name))
        print(f"=== {name} ===")
        print(
            f"  method_ids={info['methods']}  class_defs={info['classes']}  "
            f"headroom={65536 - info['methods']}"
        )
        for t in targets:
            refs = sum(1 for c, _ in info["method_list"] if c == t)
            defs = sum(1 for c in info["class_list"] if c == t)
            print(f"  {t:<8} method_ids entries={refs:<6} class_defs={defs}")
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
