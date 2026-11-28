#!/usr/bin/env python3
"""Isolate API-33 ValueAnimator$DurationScaleChangeListener in eqe/jy behind DurationScaleCompat.

Android 13 (API 33) added `android.animation.ValueAnimator$DurationScaleChangeListener`.
Because upstream compiled with `minSdk 34`, AndroidX DynamicAnimation (`eqe`/`jy`/`my`)
dropped its `SDK_INT >= 33` guard. When `MaterialButton` (e.g. Vanadium 3-dot menu)
or `CircularProgressIndicator` initializes `Leqe`, ART verifies `Leqe` -> loads `Lmy;`
(`implements DurationScaleChangeListener`) -> `NoClassDefFoundError` on API 31.

Fix (zero net method_ids change in classes.dex; compat/V33 live in classes2.dex):
  1. Keep `my.smali` (and `ny.smali`) untouched; `DurationScaleCompat` takes ONLY
     `Lny;` (which has `Object` fields only and zero API > 1 types).
  2. Put all references to `Lmy;` and `ValueAnimator.register/unregisterDurationScaleChangeListener`
     inside `uv/repair/DurationScaleV33.smali`, gated behind `SDK_INT >= 33` (`0x21`)
     in `uv/repair/DurationScaleCompat.smali`.
  3. Route `eqe.smali` and `jy.smali` through `DurationScaleCompat.register(Lny;)V`
     and `DurationScaleCompat.unregister(Lny;)V`.
"""

from __future__ import annotations

import re
from pathlib import Path

UI_FILES = [
    "smali/eqe.smali",
    "smali/jy.smali",
    "smali_classes2/uv/repair/DurationScaleCompat.smali",
    "smali_classes2/uv/repair/DurationScaleV33.smali",
]

COMPAT_SMALI = """.class public final Luv/repair/DurationScaleCompat;
.super Ljava/lang/Object;
.source "uv-repair"


.method public static register(Lny;)V
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x21

    if-lt v0, v1, :skip

    invoke-static {p0}, Luv/repair/DurationScaleV33;->register(Lny;)V

    :skip
    return-void
.end method


.method public static unregister(Lny;)V
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x21

    if-lt v0, v1, :skip

    invoke-static {p0}, Luv/repair/DurationScaleV33;->unregister(Lny;)V

    :skip
    return-void
.end method
"""

V33_SMALI = """.class public final Luv/repair/DurationScaleV33;
.super Ljava/lang/Object;
.source "uv-repair"


.method public static register(Lny;)V
    .locals 1

    if-eqz p0, :skip

    iget-object v0, p0, Lny;->a:Ljava/lang/Object;

    if-nez v0, :skip

    new-instance v0, Lmy;

    invoke-direct {v0}, Ljava/lang/Object;-><init>()V

    iput-object p0, v0, Lmy;->a:Lny;

    iput-object v0, p0, Lny;->a:Ljava/lang/Object;

    invoke-static {v0}, Landroid/animation/ValueAnimator;->registerDurationScaleChangeListener(Landroid/animation/ValueAnimator$DurationScaleChangeListener;)Z

    :skip
    return-void
.end method


.method public static unregister(Lny;)V
    .locals 1

    if-eqz p0, :skip

    iget-object v0, p0, Lny;->a:Ljava/lang/Object;

    if-eqz v0, :skip

    check-cast v0, Landroid/animation/ValueAnimator$DurationScaleChangeListener;

    invoke-static {v0}, Landroid/animation/ValueAnimator;->unregisterDurationScaleChangeListener(Landroid/animation/ValueAnimator$DurationScaleChangeListener;)Z

    const/4 v0, 0x0

    iput-object v0, p0, Lny;->a:Ljava/lang/Object;

    :skip
    return-void
.end method
"""

EQE_REG_RE = re.compile(
    r"(    :cond_3\n).*?DurationScaleChangeListener;\)(?:\S+).+?(    :cond_4)",
    re.DOTALL,
)

JY_UNREG_RE = re.compile(
    r"(    iget-object v1, v0, Lqy;->h:Lny;\n).*?DurationScaleChangeListener;\)(?:\S+).+?(    :cond_11)",
    re.DOTALL,
)


def apply(tree: Path, log=print) -> list[str]:
    """Isolate ValueAnimator$DurationScaleChangeListener behind DurationScaleCompat."""
    tree = Path(tree)

    for rel, src in (
        ("smali_classes2/uv/repair/DurationScaleCompat.smali", COMPAT_SMALI),
        ("smali_classes2/uv/repair/DurationScaleV33.smali", V33_SMALI),
    ):
        fp = tree / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(src, encoding="utf-8", newline="\n")

    # 1. eqe.smali
    eqe_p = tree / "smali/eqe.smali"
    eqe = eqe_p.read_text(encoding="utf-8")
    m1 = EQE_REG_RE.findall(eqe)
    assert len(m1) == 1, f"Expected 1 DurationScale register block in eqe.smali, got {len(m1)}"
    eqe_new = EQE_REG_RE.sub(
        r"\1    invoke-static {v1}, Luv/repair/DurationScaleCompat;->register(Lny;)V\n\n\2",
        eqe,
        count=1,
    )
    assert "Lmy;" not in eqe_new and "DurationScaleChangeListener" not in eqe_new, "Remaining ref in eqe.smali"
    eqe_p.write_text(eqe_new, encoding="utf-8", newline="\n")

    # 2. jy.smali
    jy_p = tree / "smali/jy.smali"
    jy = jy_p.read_text(encoding="utf-8")
    m2 = JY_UNREG_RE.findall(jy)
    assert len(m2) == 1, f"Expected 1 DurationScale unregister block in jy.smali, got {len(m2)}"
    jy_new = JY_UNREG_RE.sub(
        r"\1    invoke-static {v1}, Luv/repair/DurationScaleCompat;->unregister(Lny;)V\n\n\2",
        jy,
        count=1,
    )
    assert "Lmy;" not in jy_new and "DurationScaleChangeListener" not in jy_new, "Remaining ref in jy.smali"
    jy_p.write_text(jy_new, encoding="utf-8", newline="\n")

    log("  repair R16: isolated DurationScaleChangeListener in eqe/jy behind DurationScaleCompat (API>=33)")
    return UI_FILES


if __name__ == "__main__":
    import sys
    apply(Path(sys.argv[1]))
