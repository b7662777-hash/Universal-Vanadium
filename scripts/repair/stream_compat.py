#!/usr/bin/env python3
"""Replace Java 9 InputStream.readAllBytes()[B (API 33+) in qrh.a for API < 33.

Android ART added `java.io.InputStream.readAllBytes()[B` in Android 13 (API 33).
On Android 12 (API 31) and earlier, `qrh.a(String, String)[B` (VanadiumConfig
ruleset parser, `cr_VanadiumConfParser`) fails with `NoSuchMethodError` inside a
background `FutureTask`, silently disabling VanadiumConfig Subresource Filter
ruleset updates.

Fix (zero net method_id change in classes.dex; helper lives in classes2.dex):
  1. Create `uv/repair/StreamCompat.smali` providing
     `readAllBytes(Ljava/io/InputStream;)[B` implemented with a
     `ByteArrayOutputStream` + 8 KiB buffer loop (works on all Android versions).
  2. Replace `invoke-virtual {p0}, Ljava/io/InputStream;->readAllBytes()[B`
     in `smali/qrh.smali` with `StreamCompat.readAllBytes(p0)`.
"""

from __future__ import annotations

from pathlib import Path

UI_FILES = [
    "smali/qrh.smali",
    "smali_classes2/uv/repair/StreamCompat.smali",
]

STREAM_COMPAT_SMALI = """.class public final Luv/repair/StreamCompat;
.super Ljava/lang/Object;
.source "uv-repair"


.method public static readAllBytes(Ljava/io/InputStream;)[B
    .locals 4

    new-instance v0, Ljava/io/ByteArrayOutputStream;

    invoke-direct {v0}, Ljava/io/ByteArrayOutputStream;-><init>()V

    const/16 v1, 0x2000

    new-array v1, v1, [B

    :loop
    invoke-virtual {p0, v1}, Ljava/io/InputStream;->read([B)I

    move-result v2

    const/4 v3, -0x1

    if-eq v2, v3, :done

    const/4 v3, 0x0

    invoke-virtual {v0, v1, v3, v2}, Ljava/io/ByteArrayOutputStream;->write([BII)V

    goto :loop

    :done
    invoke-virtual {v0}, Ljava/io/ByteArrayOutputStream;->toByteArray()[B

    move-result-object v0

    return-object v0
.end method
"""


def apply(tree: Path, log=print) -> list[str]:
    """Route InputStream.readAllBytes() in qrh.smali through StreamCompat."""
    tree = Path(tree)

    compat_p = tree / "smali_classes2/uv/repair/StreamCompat.smali"
    compat_p.parent.mkdir(parents=True, exist_ok=True)
    compat_p.write_text(STREAM_COMPAT_SMALI, encoding="utf-8", newline="\n")

    qrh_p = tree / "smali/qrh.smali"
    qrh = qrh_p.read_text(encoding="utf-8")
    old = "    invoke-virtual {p0}, Ljava/io/InputStream;->readAllBytes()[B"
    new = "    invoke-static {p0}, Luv/repair/StreamCompat;->readAllBytes(Ljava/io/InputStream;)[B"
    assert qrh.count(old) == 1, f"Expected 1 readAllBytes in qrh.smali, got {qrh.count(old)}"
    qrh = qrh.replace(old, new, 1)
    assert "readAllBytes" not in qrh.replace(new, ""), "Unexpected remaining readAllBytes in qrh.smali"
    qrh_p.write_text(qrh, encoding="utf-8", newline="\n")

    log("  repair R12: replaced InputStream.readAllBytes()[B in qrh.smali with StreamCompat")
    return UI_FILES


if __name__ == "__main__":
    import sys
    apply(Path(sys.argv[1]))
