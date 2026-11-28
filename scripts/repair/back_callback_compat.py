#!/usr/bin/env python3
"""Isolate API-33 OnBackInvokedCallback in fq6/hq6/sq6 (Vanadium menu/popup back handler).

Android 13 (API 33) added `android.window.OnBackInvokedCallback` and
`android.window.OnBackInvokedDispatcher`. Because Chromium compiled with
`minSdk 34`, `fq6.smali` implements `OnBackInvokedCallback` directly and
`hq6.smali`/`sq6.smali` reference `OnBackInvokedDispatcher`, causing
`NoClassDefFoundError: android.window.OnBackInvokedCallback` as soon as
`s70.p` instantiates `sq6` on touch/menu open on API 31.

Fix (strictly inside classes2.dex, zero classes.dex method_id additions):
  1. Strip `.implements Landroid/window/OnBackInvokedCallback;` from `fq6.smali`
     and add `.field public c:Ljava/lang/Object;` to cache the proxy.
  2. Change `hq6.smali`'s field `r` to `Ljava/lang/Object;` and route
     `onViewAttachedToWindow` / `onViewDetachedFromWindow` through
     `uv/repair/BackCallbackCompat`.
  3. Replace the attach block in `sq6.smali` (`L656..L691`) with
     `BackCallbackCompat.onAttached(View, Lhq6;)V`.
  4. Keep all `OnBackInvoked*` types inside `uv/repair/BackCallbackV33` and
     `uv/repair/BackCallbackProxy`, gated behind `SDK_INT >= 33` (`0x21`) in
     `uv/repair/BackCallbackCompat`.
"""

from __future__ import annotations

import re
from pathlib import Path

UI_FILES = [
    "smali_classes2/fq6.smali",
    "smali_classes2/hq6.smali",
    "smali_classes2/sq6.smali",
    "smali_classes2/uv/repair/BackCallbackCompat.smali",
    "smali_classes2/uv/repair/BackCallbackV33.smali",
    "smali_classes2/uv/repair/BackCallbackProxy.smali",
]

COMPAT_SMALI = """.class public final Luv/repair/BackCallbackCompat;
.super Ljava/lang/Object;
.source "uv-repair"


.method public static onAttached(Landroid/view/View;Lhq6;)V
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x21

    if-lt v0, v1, :skip

    invoke-static {p0, p1}, Luv/repair/BackCallbackV33;->onAttached(Landroid/view/View;Lhq6;)V

    :skip
    return-void
.end method


.method public static onDetached(Lhq6;)V
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x21

    if-lt v0, v1, :skip

    invoke-static {p0}, Luv/repair/BackCallbackV33;->onDetached(Lhq6;)V

    :skip
    return-void
.end method
"""

V33_SMALI = """.class public final Luv/repair/BackCallbackV33;
.super Ljava/lang/Object;
.source "uv-repair"


.method public static onAttached(Landroid/view/View;Lhq6;)V
    .locals 3

    if-eqz p0, :skip

    if-eqz p1, :skip

    iget-object v0, p1, Lhq6;->r:Ljava/lang/Object;

    if-nez v0, :skip

    invoke-virtual {p0}, Landroid/view/View;->findOnBackInvokedDispatcher()Landroid/window/OnBackInvokedDispatcher;

    move-result-object v0

    if-eqz v0, :skip

    iget-object v1, p1, Lhq6;->s:Lfq6;

    if-eqz v1, :skip

    iget-object v2, v1, Lfq6;->c:Ljava/lang/Object;

    if-nez v2, :have

    new-instance v2, Luv/repair/BackCallbackProxy;

    invoke-direct {v2, v1}, Luv/repair/BackCallbackProxy;-><init>(Lfq6;)V

    iput-object v2, v1, Lfq6;->c:Ljava/lang/Object;

    :have
    check-cast v2, Landroid/window/OnBackInvokedCallback;

    const v1, 0xf4240

    invoke-interface {v0, v1, v2}, Landroid/window/OnBackInvokedDispatcher;->registerOnBackInvokedCallback(ILandroid/window/OnBackInvokedCallback;)V

    iput-object v0, p1, Lhq6;->r:Ljava/lang/Object;

    :skip
    return-void
.end method


.method public static onDetached(Lhq6;)V
    .locals 2

    if-eqz p0, :skip

    iget-object v0, p0, Lhq6;->r:Ljava/lang/Object;

    if-eqz v0, :skip

    iget-object v1, p0, Lhq6;->s:Lfq6;

    if-eqz v1, :clear

    iget-object v1, v1, Lfq6;->c:Ljava/lang/Object;

    if-eqz v1, :clear

    check-cast v0, Landroid/window/OnBackInvokedDispatcher;

    check-cast v1, Landroid/window/OnBackInvokedCallback;

    invoke-interface {v0, v1}, Landroid/window/OnBackInvokedDispatcher;->unregisterOnBackInvokedCallback(Landroid/window/OnBackInvokedCallback;)V

    :clear
    const/4 v0, 0x0

    iput-object v0, p0, Lhq6;->r:Ljava/lang/Object;

    :skip
    return-void
.end method
"""

PROXY_SMALI = """.class public final Luv/repair/BackCallbackProxy;
.super Ljava/lang/Object;
.source "uv-repair"

# interfaces
.implements Landroid/window/OnBackInvokedCallback;


.field public final a:Lfq6;


.method public constructor <init>(Lfq6;)V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    iput-object p1, p0, Luv/repair/BackCallbackProxy;->a:Lfq6;

    return-void
.end method


.method public final onBackInvoked()V
    .locals 1

    iget-object v0, p0, Luv/repair/BackCallbackProxy;->a:Lfq6;

    invoke-virtual {v0}, Lfq6;->onBackInvoked()V

    return-void
.end method
"""

HQ6_NEW = """.class public final Lhq6;
.super Ljava/lang/Object;
.source "chromium-VanadiumBrowser.apk-stable-812709208"

# interfaces
.implements Landroid/view/View$OnAttachStateChangeListener;


# instance fields
.field public r:Ljava/lang/Object;

.field public synthetic s:Lfq6;


# virtual methods
.method public final onViewAttachedToWindow(Landroid/view/View;)V
    .locals 0

    invoke-static {p1, p0}, Luv/repair/BackCallbackCompat;->onAttached(Landroid/view/View;Lhq6;)V

    return-void
.end method

.method public final onViewDetachedFromWindow(Landroid/view/View;)V
    .locals 0

    invoke-static {p0}, Luv/repair/BackCallbackCompat;->onDetached(Lhq6;)V

    invoke-virtual {p1, p0}, Landroid/view/View;->removeOnAttachStateChangeListener(Landroid/view/View$OnAttachStateChangeListener;)V

    return-void
.end method
"""

SQ6_ATTACH_RE = re.compile(
    r"(if-eqz p2, :cond_0\n\n).*?Lhq6;->r:Landroid/window/OnBackInvokedDispatcher;\n.*?(    :cond_0)",
    re.DOTALL,
)


def apply(tree: Path, log=print) -> list[str]:
    """Isolate OnBackInvokedCallback in fq6/hq6/sq6 behind BackCallbackCompat."""
    tree = Path(tree)

    for rel, src in (
        ("smali_classes2/uv/repair/BackCallbackCompat.smali", COMPAT_SMALI),
        ("smali_classes2/uv/repair/BackCallbackV33.smali", V33_SMALI),
        ("smali_classes2/uv/repair/BackCallbackProxy.smali", PROXY_SMALI),
    ):
        fp = tree / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(src, encoding="utf-8", newline="\n")

    # 1. fq6.smali
    fq6_p = tree / "smali_classes2/fq6.smali"
    fq6 = fq6_p.read_text(encoding="utf-8")
    iface_line = ".implements Landroid/window/OnBackInvokedCallback;\n"
    if iface_line in fq6:
        fq6 = fq6.replace(iface_line, "", 1)
    field_anchor = ".field public synthetic b:Ljava/lang/Runnable;\n"
    if ".field public c:Ljava/lang/Object;" not in fq6:
        assert fq6.count(field_anchor) == 1, "Expected 1 runnable field b in fq6.smali"
        fq6 = fq6.replace(field_anchor, field_anchor + "\n.field public c:Ljava/lang/Object;\n", 1)
    assert "OnBackInvoked" not in fq6, "Remaining OnBackInvoked ref in fq6.smali"
    fq6_p.write_text(fq6, encoding="utf-8", newline="\n")

    # 2. hq6.smali
    hq6_p = tree / "smali_classes2/hq6.smali"
    hq6 = hq6_p.read_text(encoding="utf-8")
    assert "Lhq6;" in hq6 and "Lfq6;" in hq6, "Unexpected hq6.smali contents"
    hq6_p.write_text(HQ6_NEW, encoding="utf-8", newline="\n")

    # 3. sq6.smali
    sq6_p = tree / "smali_classes2/sq6.smali"
    sq6 = sq6_p.read_text(encoding="utf-8")
    matches = SQ6_ATTACH_RE.findall(sq6)
    assert len(matches) == 1, f"Expected 1 hq6 attach block in sq6.smali, got {len(matches)}"
    sq6_new = SQ6_ATTACH_RE.sub(
        r"\1    invoke-static {p1, p0}, Luv/repair/BackCallbackCompat;->onAttached(Landroid/view/View;Lhq6;)V\n\n\2",
        sq6,
        count=1,
    )
    assert "OnBackInvoked" not in sq6_new, "Remaining OnBackInvoked ref in sq6.smali"
    sq6_p.write_text(sq6_new, encoding="utf-8", newline="\n")

    log("  repair R15: isolated fq6/hq6/sq6 OnBackInvokedCallback behind BackCallbackCompat (API>=33)")
    return UI_FILES


if __name__ == "__main__":
    import sys
    apply(Path(sys.argv[1]))
