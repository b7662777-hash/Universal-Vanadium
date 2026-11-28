#!/usr/bin/env python3
"""Guard API 30-34 AccessibilityNodeInfo$AccessibilityAction static fields in w2.<clinit>.

Upstream compiled with `minSdk 34`, stripping AndroidX's `Build.VERSION.SDK_INT`
guards inside `AccessibilityNodeInfoCompat$AccessibilityActionCompat.<clinit>` (`w2`).
When UI accessibility runs (e.g. `uiautomator dump`, TalkBack, RecyclerView a11y),
`w2.<clinit>` throws `NoSuchFieldError: ACTION_DRAG_START` on API 31 (and similarly
for API 30-34 fields depending on device API level).

`w2.<init>(Object, int, String, Lc4;, Class)` already creates a compatible fallback
`new AccessibilityNodeInfo$AccessibilityAction(id, label)` when passed `null` for
the framework action object. Guarding the 7 `sget-object v4, ...` instructions
inline inside `w2.<clinit>` using scratch registers `v0` and `v1` (both dead from
line 477 until line 971) keeps `classes.dex` net `method_ids` change at zero.
"""

from __future__ import annotations

from pathlib import Path

UI_FILES = [
    "smali/w2.smali",
]

FIELD_GUARDS = [
    ("ACTION_PRESS_AND_HOLD", 0x1E),       # API 30
    ("ACTION_IME_ENTER", 0x1E),            # API 30
    ("ACTION_DRAG_START", 0x20),           # API 32
    ("ACTION_DRAG_DROP", 0x20),            # API 32
    ("ACTION_DRAG_CANCEL", 0x20),          # API 32
    ("ACTION_SHOW_TEXT_SUGGESTIONS", 0x21),  # API 33
    ("ACTION_SCROLL_IN_DIRECTION", 0x22),  # API 34
]


def apply(tree: Path, log=print) -> list[str]:
    """Guard API 30-34 AccessibilityAction static field reads in smali/w2.smali."""
    tree = Path(tree)
    w2_p = tree / "smali/w2.smali"
    w2 = w2_p.read_text(encoding="utf-8")

    # Skip if already guarded (e.g., incremental tree)
    for idx, (field, api) in enumerate(FIELD_GUARDS):
        old = (
            f"    sget-object v4, Landroid/view/accessibility/"
            f"AccessibilityNodeInfo$AccessibilityAction;->{field}:"
            f"Landroid/view/accessibility/AccessibilityNodeInfo$AccessibilityAction;"
        )
        cnt = w2.count(old)
        assert cnt == 1, f"Expected 1 {field} in w2.smali, got {cnt}"
        lbl_no = f":uv_aa_no_{idx}"
        lbl_ok = f":uv_aa_ok_{idx}"
        guarded = (
            f"    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I\n\n"
            f"    const/16 v1, 0x{api:x}\n\n"
            f"    if-lt v0, v1, {lbl_no}\n\n"
            f"{old}\n\n"
            f"    goto {lbl_ok}\n\n"
            f"    {lbl_no}\n"
            f"    const/4 v4, 0x0\n\n"
            f"    {lbl_ok}"
        )
        w2 = w2.replace(old, guarded, 1)

    w2_p.write_text(w2, encoding="utf-8", newline="\n")
    log(f"  repair R13: guarded {len(FIELD_GUARDS)} AccessibilityAction fields (API 30-34) in w2.smali")
    return UI_FILES


if __name__ == "__main__":
    import sys
    apply(Path(sys.argv[1]))
