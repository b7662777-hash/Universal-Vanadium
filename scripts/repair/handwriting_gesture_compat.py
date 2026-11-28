#!/usr/bin/env python3
"""Isolate API-34 stylus handwriting Gesture classes in zc3.onCreateInputConnection.

Android 14 (API 34) added `SelectGesture`, `InsertGesture`, `DeleteGesture`,
`RemoveSpaceGesture`, `JoinOrSplitGesture`, `SelectRangeGesture`, and
`DeleteRangeGesture`. Because Chromium compiled with `minSdk 34`, `zc3.smali`
loads all 7 `const-class` tokens directly inside `onCreateInputConnection`, causing
`NoClassDefFoundError: android.view.inputmethod.SelectGesture` whenever the URL
bar or input connection opens on API 31.

Fix (strictly inside classes2.dex, zero classes.dex method_id additions):
  1. Create `uv/repair/HandwritingCompat.smali` (SDK_INT >= 34 check only,
     signature mentions only API-3 `Landroid/view/inputmethod/EditorInfo;`).
  2. Create `uv/repair/HandwritingV34.smali` holding the 7 `const-class` loads
     and `EditorInfo.setSupportedHandwritingGestures/Previews` calls (also
     avoiding `java.util.Set.of` on API < 30).
  3. Replace the unguarded block in `smali_classes2/zc3.smali` with a call to
     `HandwritingCompat.configureEditorInfo(EditorInfo)`.
"""

from __future__ import annotations

import re
from pathlib import Path

UI_FILES = [
    "smali_classes2/zc3.smali",
    "smali_classes2/uv/repair/HandwritingCompat.smali",
    "smali_classes2/uv/repair/HandwritingV34.smali",
]

COMPAT_SMALI = """.class public final Luv/repair/HandwritingCompat;
.super Ljava/lang/Object;
.source "uv-repair"


.method public static configureEditorInfo(Landroid/view/inputmethod/EditorInfo;)V
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x22

    if-lt v0, v1, :skip

    invoke-static {p0}, Luv/repair/HandwritingV34;->configureEditorInfo(Landroid/view/inputmethod/EditorInfo;)V

    :skip
    return-void
.end method
"""

V34_SMALI = """.class public final Luv/repair/HandwritingV34;
.super Ljava/lang/Object;
.source "uv-repair"


.method public static configureEditorInfo(Landroid/view/inputmethod/EditorInfo;)V
    .locals 7

    const-class v0, Landroid/view/inputmethod/SelectGesture;

    const-class v1, Landroid/view/inputmethod/InsertGesture;

    const-class v2, Landroid/view/inputmethod/DeleteGesture;

    const-class v3, Landroid/view/inputmethod/RemoveSpaceGesture;

    const-class v4, Landroid/view/inputmethod/JoinOrSplitGesture;

    const-class v5, Landroid/view/inputmethod/SelectRangeGesture;

    const-class v6, Landroid/view/inputmethod/DeleteRangeGesture;

    filled-new-array/range {v0 .. v6}, [Ljava/lang/Class;

    move-result-object v1

    invoke-static {v1}, Ljava/util/Arrays;->asList([Ljava/lang/Object;)Ljava/util/List;

    move-result-object v1

    invoke-virtual {p0, v1}, Landroid/view/inputmethod/EditorInfo;->setSupportedHandwritingGestures(Ljava/util/List;)V

    invoke-static {v0, v2, v5, v6}, Ljava/util/Set;->of(Ljava/lang/Object;Ljava/lang/Object;Ljava/lang/Object;Ljava/lang/Object;)Ljava/util/Set;

    move-result-object v0

    invoke-virtual {p0, v0}, Landroid/view/inputmethod/EditorInfo;->setSupportedHandwritingGesturePreviews(Ljava/util/Set;)V

    return-void
.end method
"""

BLOCK_RE = re.compile(
    r"    const-class v4, Landroid/view/inputmethod/SelectGesture;.*?"
    r"(?:invoke-static \{v1, v0\}, Luv/repair/ApiGuard;->m184\(Landroid/view/inputmethod/EditorInfo;Ljava/util/Set;\)V|"
    r"invoke-virtual \{v1, v0\}, Landroid/view/inputmethod/EditorInfo;->setSupportedHandwritingGesturePreviews\(Ljava/util/Set;\)V)",
    re.DOTALL,
)


def apply(tree: Path, log=print) -> list[str]:
    """Isolate API-34 handwriting Gesture const-class loads in zc3.smali."""
    tree = Path(tree)

    for rel, src in (
        ("smali_classes2/uv/repair/HandwritingCompat.smali", COMPAT_SMALI),
        ("smali_classes2/uv/repair/HandwritingV34.smali", V34_SMALI),
    ):
        fp = tree / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(src, encoding="utf-8", newline="\n")

    zc3_p = tree / "smali_classes2/zc3.smali"
    zc3 = zc3_p.read_text(encoding="utf-8")
    matches = BLOCK_RE.findall(zc3)
    assert len(matches) == 1, f"Expected 1 handwriting gesture block in zc3.smali, got {len(matches)}"
    zc3_new = BLOCK_RE.sub(
        "    invoke-static {v1}, Luv/repair/HandwritingCompat;->configureEditorInfo(Landroid/view/inputmethod/EditorInfo;)V",
        zc3,
        count=1,
    )
    assert "SelectGesture" not in zc3_new, "Remaining SelectGesture ref in zc3.smali"
    zc3_p.write_text(zc3_new, encoding="utf-8", newline="\n")

    log("  repair R14: isolated stylus handwriting Gesture classes behind HandwritingCompat (API>=34)")
    return UI_FILES


if __name__ == "__main__":
    import sys
    apply(Path(sys.argv[1]))
