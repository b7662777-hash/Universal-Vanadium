#!/usr/bin/env python3
"""Guard R8-folded Android 11 (API 30) UiUtils WindowInsetsController / WindowMetrics calls.

When Vanadium M158 compiled with minSdk=34, R8 stripped the API-30 (0x1e)
guards inside smali/oih.smali while leaving each method's fallback branch
(:cond_5 getRootWindowInsets, :cond_1 getSystemUiVisibility) intact.
On Android 10 (API 29, our manifest minSdk), SettingsActivity (tablet mode)
calls Loih.q(...) and hits NoSuchMethodError: View.getWindowInsetsController().

Guarding these behind SDK_INT >= 30 (0x1e) keeps zero classes.dex method
additions and routes API 29 cleanly to the existing fallback paths.
"""

from __future__ import annotations

from pathlib import Path

CHANGED = ["smali/oih.smali"]


def _replace_once(text: str, old: str, new: str, label: str) -> str:
    cnt = text.count(old)
    assert cnt == 1, f"{label}: expected 1 match, found {cnt}"
    return text.replace(old, new, 1)


def apply(tree: Path, log=print) -> list[str]:
    p = Path(tree) / "smali/oih.smali"
    t = p.read_text(encoding="utf-8")

    # 1. Loih.k(Window): getMaximumWindowMetrics() -> fallback :cond_5 (getRootWindowInsets)
    t = _replace_once(
        t,
        "    if-eqz v2, :cond_5\n\n"
        "    .line 20\n"
        "    .line 21\n"
        "    sget-object v2, Laih;->b:Laih;\n",
        "    if-eqz v2, :cond_5\n\n"
        "    sget v2, Landroid/os/Build$VERSION;->SDK_INT:I\n\n"
        "    const/16 v4, 0x1e\n\n"
        "    if-lt v2, v4, :cond_5\n\n"
        "    .line 20\n"
        "    .line 21\n"
        "    sget-object v2, Laih;->b:Laih;\n",
        "oih.k WindowMetrics API30 guard",
    )

    # 2. Loih.o(View, Z): getWindowInsetsController() -> fallback :cond_1 (expects v1 = 0x10)
    t = _replace_once(
        t,
        ".method public static o(Landroid/view/View;Z)V\n"
        "    .locals 2\n\n"
        "    .line 1\n"
        "    invoke-virtual {p0}, Landroid/view/View;->getWindowInsetsController()Landroid/view/WindowInsetsController;\n",
        ".method public static o(Landroid/view/View;Z)V\n"
        "    .locals 2\n\n"
        "    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I\n\n"
        "    const/16 v1, 0x1e\n\n"
        "    if-ge v0, v1, :uv_o_api30\n\n"
        "    const/16 v1, 0x10\n\n"
        "    goto :cond_1\n\n"
        "    :uv_o_api30\n"
        "    .line 1\n"
        "    invoke-virtual {p0}, Landroid/view/View;->getWindowInsetsController()Landroid/view/WindowInsetsController;\n",
        "oih.o WindowInsetsController API30 guard",
    )

    # 3. Loih.q(View, Z): getWindowInsetsController() -> fallback :cond_1 (setSystemUiVisibility)
    t = _replace_once(
        t,
        ".method public static q(Landroid/view/View;Z)V\n"
        "    .locals 1\n\n"
        "    .line 1\n"
        "    invoke-virtual {p0}, Landroid/view/View;->getWindowInsetsController()Landroid/view/WindowInsetsController;\n",
        ".method public static q(Landroid/view/View;Z)V\n"
        "    .locals 2\n\n"
        "    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I\n\n"
        "    const/16 v1, 0x1e\n\n"
        "    if-lt v0, v1, :cond_1\n\n"
        "    .line 1\n"
        "    invoke-virtual {p0}, Landroid/view/View;->getWindowInsetsController()Landroid/view/WindowInsetsController;\n",
        "oih.q WindowInsetsController API30 guard",
    )

    p.write_text(t, encoding="utf-8", newline="\n")
    log("  repair R17: API<30 routes oih WindowMetrics/WindowInsetsController to fallbacks")
    return list(CHANGED)
