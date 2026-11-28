#!/usr/bin/env python3
"""Guard android.app.LocaleManager (API 33+) for API < 33.

Upstream compiled with `minSdk 34`, stripping Java `Build.VERSION.SDK_INT >= 33`
checks around `Context.getSystemService("locale")` casts (`check-cast vX,
Landroid/app/LocaleManager;`) and calls in `o60`, `m60`, `c30`, `h3c`, and `jpe`.
Even when `ApiGuard` guarded the method call, executing or verifying `check-cast`
against `Landroid/app/LocaleManager;` throws `NoClassDefFoundError` on API 31/32,
and returning `null` instead of `LocaleList` would NPE at `LocaleList.isEmpty()` /
`LocaleList.size()`.

Fix (zero net method_id change to classes.dex; helpers live in classes2.dex):
  1. Create `uv/repair/LocaleManagerCompat.smali` (SDK_INT >= 33 check only,
     signatures use `Ljava/lang/Object;`, falling back to
     `LocaleList.getEmptyLocaleList()` / `LocaleList.getDefault()` / no-op).
  2. Create `uv/repair/LocaleManagerV33.smali` holding the actual
     `check-cast LocaleManager` and API-33 invocations.
  3. Remove the 6 direct `check-cast ..., Landroid/app/LocaleManager;` lines and
     route the 8 calls in `o60`, `m60`, `c30`, `h3c`, and `jpe` through
     `LocaleManagerCompat`.
"""

from __future__ import annotations

from pathlib import Path

UI_FILES = [
    "smali/o60.smali",
    "smali/m60.smali",
    "smali/c30.smali",
    "smali/h3c.smali",
    "smali/jpe.smali",
    "smali_classes2/uv/repair/LocaleManagerCompat.smali",
    "smali_classes2/uv/repair/LocaleManagerV33.smali",
]

COMPAT_SMALI = """.class public final Luv/repair/LocaleManagerCompat;
.super Ljava/lang/Object;
.source "uv-repair"


.method public static getApplicationLocales(Ljava/lang/Object;)Landroid/os/LocaleList;
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x21

    if-lt v0, v1, :old

    if-eqz p0, :old

    invoke-static {p0}, Luv/repair/LocaleManagerV33;->getApplicationLocales(Ljava/lang/Object;)Landroid/os/LocaleList;

    move-result-object v0

    return-object v0

    :old
    invoke-static {}, Landroid/os/LocaleList;->getEmptyLocaleList()Landroid/os/LocaleList;

    move-result-object v0

    return-object v0
.end method


.method public static getSystemLocales(Ljava/lang/Object;)Landroid/os/LocaleList;
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x21

    if-lt v0, v1, :old

    if-eqz p0, :old

    invoke-static {p0}, Luv/repair/LocaleManagerV33;->getSystemLocales(Ljava/lang/Object;)Landroid/os/LocaleList;

    move-result-object v0

    return-object v0

    :old
    invoke-static {}, Landroid/os/LocaleList;->getDefault()Landroid/os/LocaleList;

    move-result-object v0

    return-object v0
.end method


.method public static setApplicationLocales(Ljava/lang/Object;Landroid/os/LocaleList;)V
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x21

    if-lt v0, v1, :skip

    if-eqz p0, :skip

    invoke-static {p0, p1}, Luv/repair/LocaleManagerV33;->setApplicationLocales(Ljava/lang/Object;Landroid/os/LocaleList;)V

    :skip
    return-void
.end method
"""

V33_SMALI = """.class public final Luv/repair/LocaleManagerV33;
.super Ljava/lang/Object;
.source "uv-repair"


.method public static getApplicationLocales(Ljava/lang/Object;)Landroid/os/LocaleList;
    .locals 0

    check-cast p0, Landroid/app/LocaleManager;

    invoke-virtual {p0}, Landroid/app/LocaleManager;->getApplicationLocales()Landroid/os/LocaleList;

    move-result-object p0

    return-object p0
.end method


.method public static getSystemLocales(Ljava/lang/Object;)Landroid/os/LocaleList;
    .locals 0

    check-cast p0, Landroid/app/LocaleManager;

    invoke-virtual {p0}, Landroid/app/LocaleManager;->getSystemLocales()Landroid/os/LocaleList;

    move-result-object p0

    return-object p0
.end method


.method public static setApplicationLocales(Ljava/lang/Object;Landroid/os/LocaleList;)V
    .locals 0

    check-cast p0, Landroid/app/LocaleManager;

    invoke-virtual {p0, p1}, Landroid/app/LocaleManager;->setApplicationLocales(Landroid/os/LocaleList;)V

    return-void
.end method
"""


def _replace_exact_n(
    text: str, candidates: list[str], replacement: str, expected: int, label: str
) -> str:
    for old in candidates:
        cnt = text.count(old)
        if cnt == expected:
            return text.replace(old, replacement)
    raise AssertionError(
        f"Expected {expected} matches for {label}; counts={[text.count(c) for c in candidates]}"
    )


def apply(tree: Path, log=print) -> list[str]:
    """Remove direct LocaleManager references and route via LocaleManagerCompat."""
    tree = Path(tree)

    for rel, src in (
        ("smali_classes2/uv/repair/LocaleManagerCompat.smali", COMPAT_SMALI),
        ("smali_classes2/uv/repair/LocaleManagerV33.smali", V33_SMALI),
    ):
        fp = tree / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(src, encoding="utf-8", newline="\n")

    specs = [
        (
            "smali/o60.smali",
            [("    check-cast v0, Landroid/app/LocaleManager;\n", 1)],
            [(
                [
                    "    invoke-static {v0}, Luv/repair/ApiGuard;->m22(Landroid/app/LocaleManager;)Landroid/os/LocaleList;",
                    "    invoke-virtual {v0}, Landroid/app/LocaleManager;->getApplicationLocales()Landroid/os/LocaleList;",
                ],
                "    invoke-static {v0}, Luv/repair/LocaleManagerCompat;->getApplicationLocales(Ljava/lang/Object;)Landroid/os/LocaleList;",
                1,
                "o60.getApplicationLocales",
            )],
        ),
        (
            "smali/m60.smali",
            [("    check-cast v1, Landroid/app/LocaleManager;\n", 1)],
            [(
                [
                    "    invoke-static {v1, v0}, Luv/repair/ApiGuard;->m24(Landroid/app/LocaleManager;Landroid/os/LocaleList;)V",
                    "    invoke-virtual {v1, v0}, Landroid/app/LocaleManager;->setApplicationLocales(Landroid/os/LocaleList;)V",
                ],
                "    invoke-static {v1, v0}, Luv/repair/LocaleManagerCompat;->setApplicationLocales(Ljava/lang/Object;Landroid/os/LocaleList;)V",
                2,
                "m60.setApplicationLocales",
            )],
        ),
        (
            "smali/c30.smali",
            [("    check-cast v1, Landroid/app/LocaleManager;\n", 2)],
            [
                (
                    [
                        "    invoke-static {v1}, Luv/repair/ApiGuard;->m22(Landroid/app/LocaleManager;)Landroid/os/LocaleList;",
                        "    invoke-virtual {v1}, Landroid/app/LocaleManager;->getApplicationLocales()Landroid/os/LocaleList;",
                    ],
                    "    invoke-static {v1}, Luv/repair/LocaleManagerCompat;->getApplicationLocales(Ljava/lang/Object;)Landroid/os/LocaleList;",
                    1,
                    "c30.getApplicationLocales",
                ),
                (
                    [
                        "    invoke-static {v1, v3}, Luv/repair/ApiGuard;->m24(Landroid/app/LocaleManager;Landroid/os/LocaleList;)V",
                        "    invoke-virtual {v1, v3}, Landroid/app/LocaleManager;->setApplicationLocales(Landroid/os/LocaleList;)V",
                    ],
                    "    invoke-static {v1, v3}, Luv/repair/LocaleManagerCompat;->setApplicationLocales(Ljava/lang/Object;Landroid/os/LocaleList;)V",
                    1,
                    "c30.setApplicationLocales",
                ),
            ],
        ),
        (
            "smali/h3c.smali",
            [("    check-cast v8, Landroid/app/LocaleManager;\n", 1)],
            [(
                [
                    "    invoke-static {v8}, Luv/repair/ApiGuard;->m23(Landroid/app/LocaleManager;)Landroid/os/LocaleList;",
                    "    invoke-virtual {v8}, Landroid/app/LocaleManager;->getSystemLocales()Landroid/os/LocaleList;",
                ],
                "    invoke-static {v8}, Luv/repair/LocaleManagerCompat;->getSystemLocales(Ljava/lang/Object;)Landroid/os/LocaleList;",
                1,
                "h3c.getSystemLocales",
            )],
        ),
        (
            "smali/jpe.smali",
            [("    check-cast v0, Landroid/app/LocaleManager;\n", 1)],
            [(
                [
                    "    invoke-static {v0, v5}, Luv/repair/ApiGuard;->m24(Landroid/app/LocaleManager;Landroid/os/LocaleList;)V",
                    "    invoke-virtual {v0, v5}, Landroid/app/LocaleManager;->setApplicationLocales(Landroid/os/LocaleList;)V",
                ],
                "    invoke-static {v0, v5}, Luv/repair/LocaleManagerCompat;->setApplicationLocales(Ljava/lang/Object;Landroid/os/LocaleList;)V",
                2,
                "jpe.setApplicationLocales",
            )],
        ),
    ]

    for rel, casts, calls in specs:
        p = tree / rel
        txt = p.read_text(encoding="utf-8")
        for cast_line, expected in casts:
            assert txt.count(cast_line) == expected, f"Expected {expected} casts in {rel}, got {txt.count(cast_line)}"
            txt = txt.replace(cast_line, "")
        for cands, repl, expected, label in calls:
            txt = _replace_exact_n(txt, cands, repl, expected, label)
        assert "Landroid/app/LocaleManager;" not in txt, f"Remaining android.app.LocaleManager ref in {rel}"
        p.write_text(txt, encoding="utf-8", newline="\n")

    log("  repair R11: isolated android.app.LocaleManager behind LocaleManagerCompat (API>=33)")
    return UI_FILES


if __name__ == "__main__":
    import sys
    apply(Path(sys.argv[1]))
