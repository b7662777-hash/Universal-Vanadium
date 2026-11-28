#!/usr/bin/env python3
"""Guard UiModeManager$ContrastChangeListener (API 34+) for API < 34.

On Android 12 (API 31) through Android 13 (API 33),
`android.app.UiModeManager$ContrastChangeListener` does not exist. Because `o3`
directly implements that interface and `r3`/`ba0` reference it via `Lr3;->y:Lo3;`
and `ApiGuard.m30`/`m31`, ART throws `NoClassDefFoundError` during
`AccessibilityState.c()` -> `new Lr3;`, crashing immediately after native init.

Fix (strictly inside classes2.dex, zero classes.dex method_id additions):
  1. Remove `.implements Landroid/app/UiModeManager$ContrastChangeListener;` from
     `o3.smali` and add `.field public b:Ljava/lang/Object;` to cache the proxy.
  2. Put the interface implementation in `uv/repair/ContrastListenerProxy.smali`
     and the registration/unregistration calls in `uv/repair/ContrastChangeV34.smali`.
  3. Put ONLY an `SDK_INT >= 34` check (`0x22`) in `uv/repair/ContrastChangeCompat.smali`
     whose signatures mention only `(UiModeManager, Executor, Lo3)V` and
     `(UiModeManager, Lo3)V` (all API <= 28 / app types), so ART never loads
     `ContrastChangeV34` or `ContrastListenerProxy` on API < 34.
  4. Route `addContrastChangeListener` in `r3.smali` and `removeContrastChangeListener`
     in `ba0.smali` through `ContrastChangeCompat`.
"""

from __future__ import annotations

from pathlib import Path

UI_FILES = [
    "smali_classes2/o3.smali",
    "smali_classes2/r3.smali",
    "smali_classes2/ba0.smali",
    "smali_classes2/uv/repair/ContrastChangeCompat.smali",
    "smali_classes2/uv/repair/ContrastChangeV34.smali",
    "smali_classes2/uv/repair/ContrastListenerProxy.smali",
]

COMPAT_SMALI = """.class public final Luv/repair/ContrastChangeCompat;
.super Ljava/lang/Object;
.source "uv-repair"


.method public static register(Landroid/app/UiModeManager;Ljava/util/concurrent/Executor;Lo3;)V
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x22

    if-lt v0, v1, :skip

    invoke-static {p0, p1, p2}, Luv/repair/ContrastChangeV34;->register(Landroid/app/UiModeManager;Ljava/util/concurrent/Executor;Lo3;)V

    :skip
    return-void
.end method


.method public static unregister(Landroid/app/UiModeManager;Lo3;)V
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x22

    if-lt v0, v1, :skip

    invoke-static {p0, p1}, Luv/repair/ContrastChangeV34;->unregister(Landroid/app/UiModeManager;Lo3;)V

    :skip
    return-void
.end method
"""

V34_SMALI = """.class public final Luv/repair/ContrastChangeV34;
.super Ljava/lang/Object;
.source "uv-repair"


.method public static register(Landroid/app/UiModeManager;Ljava/util/concurrent/Executor;Lo3;)V
    .locals 1

    if-eqz p0, :skip

    if-eqz p1, :skip

    if-eqz p2, :skip

    iget-object v0, p2, Lo3;->b:Ljava/lang/Object;

    if-nez v0, :have

    new-instance v0, Luv/repair/ContrastListenerProxy;

    invoke-direct {v0, p2}, Luv/repair/ContrastListenerProxy;-><init>(Lo3;)V

    iput-object v0, p2, Lo3;->b:Ljava/lang/Object;

    :have
    check-cast v0, Landroid/app/UiModeManager$ContrastChangeListener;

    invoke-virtual {p0, p1, v0}, Landroid/app/UiModeManager;->addContrastChangeListener(Ljava/util/concurrent/Executor;Landroid/app/UiModeManager$ContrastChangeListener;)V

    :skip
    return-void
.end method


.method public static unregister(Landroid/app/UiModeManager;Lo3;)V
    .locals 1

    if-eqz p0, :skip

    if-eqz p1, :skip

    iget-object v0, p1, Lo3;->b:Ljava/lang/Object;

    if-eqz v0, :skip

    check-cast v0, Landroid/app/UiModeManager$ContrastChangeListener;

    invoke-virtual {p0, v0}, Landroid/app/UiModeManager;->removeContrastChangeListener(Landroid/app/UiModeManager$ContrastChangeListener;)V

    const/4 v0, 0x0

    iput-object v0, p1, Lo3;->b:Ljava/lang/Object;

    :skip
    return-void
.end method
"""

PROXY_SMALI = """.class public final Luv/repair/ContrastListenerProxy;
.super Ljava/lang/Object;
.source "uv-repair"

# interfaces
.implements Landroid/app/UiModeManager$ContrastChangeListener;


.field public final a:Lo3;


.method public constructor <init>(Lo3;)V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    iput-object p1, p0, Luv/repair/ContrastListenerProxy;->a:Lo3;

    return-void
.end method


.method public final onContrastChanged(F)V
    .locals 1

    iget-object v0, p0, Luv/repair/ContrastListenerProxy;->a:Lo3;

    invoke-virtual {v0, p1}, Lo3;->onContrastChanged(F)V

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
    """Rewrite UiModeManager$ContrastChangeListener usage behind ContrastChangeCompat."""
    tree = Path(tree)

    for rel, src in (
        ("smali_classes2/uv/repair/ContrastChangeCompat.smali", COMPAT_SMALI),
        ("smali_classes2/uv/repair/ContrastChangeV34.smali", V34_SMALI),
        ("smali_classes2/uv/repair/ContrastListenerProxy.smali", PROXY_SMALI),
    ):
        fp = tree / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(src, encoding="utf-8", newline="\n")

    # 1. o3.smali: strip API-34 interface and add proxy cache field
    o3_p = tree / "smali_classes2/o3.smali"
    o3 = o3_p.read_text(encoding="utf-8")
    iface_line = ".implements Landroid/app/UiModeManager$ContrastChangeListener;\n"
    assert o3.count(iface_line) == 1, "Expected 1 ContrastChangeListener implements in o3.smali"
    o3 = o3.replace(iface_line, "", 1)

    field_anchor = ".field public synthetic a:Lr3;\n"
    assert o3.count(field_anchor) == 1, "Expected 1 synthetic field a in o3.smali"
    o3 = o3.replace(field_anchor, field_anchor + "\n.field public b:Ljava/lang/Object;\n", 1)
    assert "ContrastChangeListener" not in o3, "Remaining listener ref in o3.smali"
    o3_p.write_text(o3, encoding="utf-8", newline="\n")

    # 2. r3.smali: route register call through ContrastChangeCompat
    r3_p = tree / "smali_classes2/r3.smali"
    r3 = r3_p.read_text(encoding="utf-8")
    r3 = _replace_one_of(
        r3,
        [
            "    invoke-static {v1, v0, v2}, Luv/repair/ApiGuard;->m30(Landroid/app/UiModeManager;Ljava/util/concurrent/Executor;Landroid/app/UiModeManager$ContrastChangeListener;)V",
            "    invoke-virtual {v1, v0, v2}, Landroid/app/UiModeManager;->addContrastChangeListener(Ljava/util/concurrent/Executor;Landroid/app/UiModeManager$ContrastChangeListener;)V",
        ],
        "    invoke-static {v1, v0, v2}, Luv/repair/ContrastChangeCompat;->register(Landroid/app/UiModeManager;Ljava/util/concurrent/Executor;Lo3;)V",
        "r3 addContrastChangeListener",
    )
    assert "ContrastChangeListener" not in r3, "Remaining listener ref in r3.smali"
    r3_p.write_text(r3, encoding="utf-8", newline="\n")

    # 3. ba0.smali: route unregister call through ContrastChangeCompat
    ba0_p = tree / "smali_classes2/ba0.smali"
    ba0 = ba0_p.read_text(encoding="utf-8")
    ba0 = _replace_one_of(
        ba0,
        [
            "    invoke-static {p2, v0}, Luv/repair/ApiGuard;->m31(Landroid/app/UiModeManager;Landroid/app/UiModeManager$ContrastChangeListener;)V",
            "    invoke-virtual {p2, v0}, Landroid/app/UiModeManager;->removeContrastChangeListener(Landroid/app/UiModeManager$ContrastChangeListener;)V",
        ],
        "    invoke-static {p2, v0}, Luv/repair/ContrastChangeCompat;->unregister(Landroid/app/UiModeManager;Lo3;)V",
        "ba0 removeContrastChangeListener",
    )
    assert "ContrastChangeListener" not in ba0, "Remaining listener ref in ba0.smali"
    ba0_p.write_text(ba0, encoding="utf-8", newline="\n")

    log("  repair R10: isolated UiModeManager$ContrastChangeListener behind ContrastChangeCompat (API>=34)")
    return UI_FILES


if __name__ == "__main__":
    import sys
    apply(Path(sys.argv[1]))
