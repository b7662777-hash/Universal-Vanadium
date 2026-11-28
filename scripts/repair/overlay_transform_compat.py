#!/usr/bin/env python3
"""Guard AttachedSurfaceControl$OnBufferTransformHintChangedListener (API 32+) for API < 32.

On Android 12 (API 31) and earlier, `AttachedSurfaceControl$OnBufferTransformHintChangedListener`
does not exist. Because the upstream APK compiled with `minSdk 34`, `WindowAndroid`
and `hna` directly reference/implement that interface unconditionally, causing
`NoClassDefFoundError` when `WindowAndroid` is verified in `bf2.u1`.

Fix (strictly inside classes2.dex, zero classes.dex method_id additions):
  1. Remove `.implements ...OnBufferTransformHintChangedListener;` from `hna.smali`
     and add `.field public e:Ljava/lang/Object;` to cache the listener proxy.
  2. Put the interface implementation in `uv/repair/TransformListenerProxy.smali`
     and the registration calls in `uv/repair/OverlayTransformV32.smali`.
  3. Put ONLY an `SDK_INT >= 32` check in `uv/repair/OverlayTransformCompat.smali`
     whose signature mentions only `(AttachedSurfaceControl, Lhna)V` (both API 30+),
     so ART never loads `OverlayTransformV32` or `TransformListenerProxy` on API < 32.
  4. Route the 3 `add/removeOnBufferTransformHintChangedListener` calls in
     `WindowAndroid.smali` and `hna.smali` through `OverlayTransformCompat`.
"""

from __future__ import annotations

from pathlib import Path

UI_FILES = [
    "smali_classes2/org/chromium/ui/base/WindowAndroid.smali",
    "smali_classes2/hna.smali",
    "smali_classes2/uv/repair/OverlayTransformCompat.smali",
    "smali_classes2/uv/repair/OverlayTransformV32.smali",
    "smali_classes2/uv/repair/TransformListenerProxy.smali",
]

COMPAT_SMALI = """.class public final Luv/repair/OverlayTransformCompat;
.super Ljava/lang/Object;
.source "uv-repair"


.method public static add(Landroid/view/AttachedSurfaceControl;Lhna;)V
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x20

    if-lt v0, v1, :skip

    invoke-static {p0, p1}, Luv/repair/OverlayTransformV32;->add(Landroid/view/AttachedSurfaceControl;Lhna;)V

    :skip
    return-void
.end method


.method public static remove(Landroid/view/AttachedSurfaceControl;Lhna;)V
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x20

    if-lt v0, v1, :skip

    invoke-static {p0, p1}, Luv/repair/OverlayTransformV32;->remove(Landroid/view/AttachedSurfaceControl;Lhna;)V

    :skip
    return-void
.end method
"""

V32_SMALI = """.class public final Luv/repair/OverlayTransformV32;
.super Ljava/lang/Object;
.source "uv-repair"


.method public static add(Landroid/view/AttachedSurfaceControl;Lhna;)V
    .locals 1

    if-eqz p0, :skip

    if-eqz p1, :skip

    iget-object v0, p1, Lhna;->e:Ljava/lang/Object;

    if-nez v0, :have

    new-instance v0, Luv/repair/TransformListenerProxy;

    invoke-direct {v0, p1}, Luv/repair/TransformListenerProxy;-><init>(Lhna;)V

    iput-object v0, p1, Lhna;->e:Ljava/lang/Object;

    :have
    check-cast v0, Landroid/view/AttachedSurfaceControl$OnBufferTransformHintChangedListener;

    invoke-interface {p0, v0}, Landroid/view/AttachedSurfaceControl;->addOnBufferTransformHintChangedListener(Landroid/view/AttachedSurfaceControl$OnBufferTransformHintChangedListener;)V

    :skip
    return-void
.end method


.method public static remove(Landroid/view/AttachedSurfaceControl;Lhna;)V
    .locals 1

    if-eqz p0, :skip

    if-eqz p1, :skip

    iget-object v0, p1, Lhna;->e:Ljava/lang/Object;

    if-eqz v0, :skip

    check-cast v0, Landroid/view/AttachedSurfaceControl$OnBufferTransformHintChangedListener;

    invoke-interface {p0, v0}, Landroid/view/AttachedSurfaceControl;->removeOnBufferTransformHintChangedListener(Landroid/view/AttachedSurfaceControl$OnBufferTransformHintChangedListener;)V

    :skip
    return-void
.end method
"""

PROXY_SMALI = """.class public final Luv/repair/TransformListenerProxy;
.super Ljava/lang/Object;
.source "uv-repair"

# interfaces
.implements Landroid/view/AttachedSurfaceControl$OnBufferTransformHintChangedListener;


.field public final a:Lhna;


.method public constructor <init>(Lhna;)V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    iput-object p1, p0, Luv/repair/TransformListenerProxy;->a:Lhna;

    return-void
.end method


.method public final onBufferTransformHintChanged(I)V
    .locals 1

    iget-object v0, p0, Luv/repair/TransformListenerProxy;->a:Lhna;

    invoke-virtual {v0, p1}, Lhna;->onBufferTransformHintChanged(I)V

    return-void
.end method
"""


def _replace_one_of(text: str, candidates: list[str], replacement: str, label: str) -> str:
    for old in candidates:
        cnt = text.count(old)
        if cnt == 1:
            return text.replace(old, replacement, 1)
    raise AssertionError(f"Expected 1 match for {label}; counts={[text.count(c) for c in candidates]}")


def apply(tree: Path, log=print) -> list[str]:
    tree = Path(tree)

    for rel, src in (
        ("smali_classes2/uv/repair/OverlayTransformCompat.smali", COMPAT_SMALI),
        ("smali_classes2/uv/repair/OverlayTransformV32.smali", V32_SMALI),
        ("smali_classes2/uv/repair/TransformListenerProxy.smali", PROXY_SMALI),
    ):
        fp = tree / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(src, encoding="utf-8", newline="\n")

    # 1. hna.smali: strip API-32 interface, add proxy cache field, route add call
    hna_p = tree / "smali_classes2/hna.smali"
    hna = hna_p.read_text(encoding="utf-8")
    iface_line = ".implements Landroid/view/AttachedSurfaceControl$OnBufferTransformHintChangedListener;\n"
    assert hna.count(iface_line) == 1, "Expected 1 OnBufferTransformHintChangedListener implements in hna.smali"
    hna = hna.replace(iface_line, "", 1)

    field_anchor = ".field public d:Z\n"
    assert hna.count(field_anchor) == 1, "Expected 1 field d in hna.smali"
    hna = hna.replace(field_anchor, field_anchor + "\n.field public e:Ljava/lang/Object;\n", 1)

    hna = _replace_one_of(
        hna,
        [
            "    invoke-static {p1, p0}, Luv/repair/ApiGuard;->m120(Landroid/view/AttachedSurfaceControl;Landroid/view/AttachedSurfaceControl$OnBufferTransformHintChangedListener;)V",
            "    invoke-interface {p1, p0}, Landroid/view/AttachedSurfaceControl;->addOnBufferTransformHintChangedListener(Landroid/view/AttachedSurfaceControl$OnBufferTransformHintChangedListener;)V",
        ],
        "    invoke-static {p1, p0}, Luv/repair/OverlayTransformCompat;->add(Landroid/view/AttachedSurfaceControl;Lhna;)V",
        "hna addOnBufferTransformHintChangedListener",
    )
    assert "OnBufferTransformHintChangedListener" not in hna, "Remaining listener ref in hna.smali"
    hna_p.write_text(hna, encoding="utf-8", newline="\n")

    # 2. WindowAndroid.smali: route add and remove calls through OverlayTransformCompat
    wa_p = tree / "smali_classes2/org/chromium/ui/base/WindowAndroid.smali"
    wa = wa_p.read_text(encoding="utf-8")
    wa = _replace_one_of(
        wa,
        [
            "    invoke-static {v1, v6}, Luv/repair/ApiGuard;->m120(Landroid/view/AttachedSurfaceControl;Landroid/view/AttachedSurfaceControl$OnBufferTransformHintChangedListener;)V",
            "    invoke-interface {v1, v6}, Landroid/view/AttachedSurfaceControl;->addOnBufferTransformHintChangedListener(Landroid/view/AttachedSurfaceControl$OnBufferTransformHintChangedListener;)V",
        ],
        "    invoke-static {v1, v6}, Luv/repair/OverlayTransformCompat;->add(Landroid/view/AttachedSurfaceControl;Lhna;)V",
        "WindowAndroid addOnBufferTransformHintChangedListener",
    )
    wa = _replace_one_of(
        wa,
        [
            "    invoke-static {v2, v0}, Luv/repair/ApiGuard;->m122(Landroid/view/AttachedSurfaceControl;Landroid/view/AttachedSurfaceControl$OnBufferTransformHintChangedListener;)V",
            "    invoke-interface {v2, v0}, Landroid/view/AttachedSurfaceControl;->removeOnBufferTransformHintChangedListener(Landroid/view/AttachedSurfaceControl$OnBufferTransformHintChangedListener;)V",
        ],
        "    invoke-static {v2, v0}, Luv/repair/OverlayTransformCompat;->remove(Landroid/view/AttachedSurfaceControl;Lhna;)V",
        "WindowAndroid removeOnBufferTransformHintChangedListener",
    )
    assert "OnBufferTransformHintChangedListener" not in wa, "Remaining listener ref in WindowAndroid.smali"
    wa_p.write_text(wa, encoding="utf-8", newline="\n")

    log("  repair R8: isolated AttachedSurfaceControl$OnBufferTransformHintChangedListener behind OverlayTransformCompat (API>=32)")
    return UI_FILES


if __name__ == "__main__":
    import sys
    apply(Path(sys.argv[1]))
