#!/usr/bin/env python3
"""Fix Material 3 dynamic system color compatibility for minSdkVersion 29..33.

Because the official Vanadium APK was compiled with minSdkVersion=34, aapt2
collapsed Material 3's `values-v31` and `values-v34` qualifiers into the
unqualified `res/values/` directory. As a result, `res/values/colors.xml` and
`res/values/styles.xml` directly reference Android 14+ (`@android:color/system_*`)
and Android 12+ (`@android:color/system_accent*`, `system_neutral*`) framework
resources, causing `Resources$NotFoundException: Resource ID #0x106006c`
(`system_surface_light`) when inflating themes on Android 12 (API 31).

This repair restores proper resource qualifier separation without changing any
resource IDs in `res/values/public.xml`:
  1. `res/values-v34/` keeps the exact original API 34+ `@android:color/system_*`
     color and style definitions, preserving 100% identical behavior on API 34+.
  2. `res/values-v31/` provides Android 12-13 (API 31-33) compatibility by
     mapping API 34 roles onto Android 12's `system_accent{1,2,3}_*` and
     `system_neutral{1,2}_*` dynamic tokens (plus static M3 error colors).
  3. `res/values/` (base fallback for API 29-30) replaces all `system_*` refs
     with static Material 3 baseline hex colors.
"""

from __future__ import annotations

import re
from pathlib import Path

# API 34+ system color -> Android 12+ (API 31) dynamic tonal palette token or static error hex.
API31_MAP: dict[str, str] = {
    # Primary Light
    "system_primary_light": "@android:color/system_accent1_600",
    "system_on_primary_light": "@android:color/system_accent1_0",
    "system_primary_container_light": "@android:color/system_accent1_100",
    "system_on_primary_container_light": "@android:color/system_accent1_900",
    # Secondary Light
    "system_secondary_light": "@android:color/system_accent2_600",
    "system_on_secondary_light": "@android:color/system_accent2_0",
    "system_secondary_container_light": "@android:color/system_accent2_100",
    "system_on_secondary_container_light": "@android:color/system_accent2_900",
    # Tertiary Light
    "system_tertiary_light": "@android:color/system_accent3_600",
    "system_on_tertiary_light": "@android:color/system_accent3_0",
    "system_tertiary_container_light": "@android:color/system_accent3_100",
    "system_on_tertiary_container_light": "@android:color/system_accent3_900",
    # Neutral / Surface Light
    "system_background_light": "@android:color/system_neutral1_10",
    "system_on_background_light": "@android:color/system_neutral1_900",
    "system_surface_light": "@android:color/system_neutral1_10",
    "system_on_surface_light": "@android:color/system_neutral1_900",
    "system_surface_variant_light": "@android:color/system_neutral2_100",
    "system_on_surface_variant_light": "@android:color/system_neutral2_700",
    "system_outline_light": "@android:color/system_neutral2_500",
    "system_outline_variant_light": "@android:color/system_neutral2_200",
    "system_surface_bright_light": "@android:color/system_neutral1_10",
    "system_surface_dim_light": "@android:color/system_neutral1_100",
    "system_surface_container_lowest_light": "@android:color/system_neutral1_0",
    "system_surface_container_low_light": "@android:color/system_neutral1_50",
    "system_surface_container_light": "@android:color/system_neutral1_50",
    "system_surface_container_high_light": "@android:color/system_neutral1_100",
    "system_surface_container_highest_light": "@android:color/system_neutral1_100",
    # Error Light (no framework error token in API 31)
    "system_error_light": "#ffb3261e",
    "system_on_error_light": "#ffffffff",
    "system_error_container_light": "#fff9dedc",
    "system_on_error_container_light": "#ff410e0b",
    # Primary Dark
    "system_primary_dark": "@android:color/system_accent1_200",
    "system_on_primary_dark": "@android:color/system_accent1_800",
    "system_primary_container_dark": "@android:color/system_accent1_700",
    "system_on_primary_container_dark": "@android:color/system_accent1_100",
    # Secondary Dark
    "system_secondary_dark": "@android:color/system_accent2_200",
    "system_on_secondary_dark": "@android:color/system_accent2_800",
    "system_secondary_container_dark": "@android:color/system_accent2_700",
    "system_on_secondary_container_dark": "@android:color/system_accent2_100",
    # Tertiary Dark
    "system_tertiary_dark": "@android:color/system_accent3_200",
    "system_on_tertiary_dark": "@android:color/system_accent3_800",
    "system_tertiary_container_dark": "@android:color/system_accent3_700",
    "system_on_tertiary_container_dark": "@android:color/system_accent3_100",
    # Neutral / Surface Dark
    "system_background_dark": "@android:color/system_neutral1_900",
    "system_on_background_dark": "@android:color/system_neutral1_100",
    "system_surface_dark": "@android:color/system_neutral1_900",
    "system_on_surface_dark": "@android:color/system_neutral1_100",
    "system_surface_variant_dark": "@android:color/system_neutral2_700",
    "system_on_surface_variant_dark": "@android:color/system_neutral2_200",
    "system_outline_dark": "@android:color/system_neutral2_400",
    "system_outline_variant_dark": "@android:color/system_neutral2_700",
    "system_surface_bright_dark": "@android:color/system_neutral1_700",
    "system_surface_dim_dark": "@android:color/system_neutral1_900",
    "system_surface_container_lowest_dark": "@android:color/system_neutral1_1000",
    "system_surface_container_low_dark": "@android:color/system_neutral1_900",
    "system_surface_container_dark": "@android:color/system_neutral1_800",
    "system_surface_container_high_dark": "@android:color/system_neutral1_800",
    "system_surface_container_highest_dark": "@android:color/system_neutral1_800",
    # Error Dark
    "system_error_dark": "#fff2b8b5",
    "system_on_error_dark": "#ff601410",
    "system_error_container_dark": "#ff8c1d18",
    "system_on_error_container_dark": "#fff9dedc",
    # Fixed roles (shared across themes)
    "system_primary_fixed": "@android:color/system_accent1_100",
    "system_primary_fixed_dim": "@android:color/system_accent1_200",
    "system_on_primary_fixed": "@android:color/system_accent1_900",
    "system_on_primary_fixed_variant": "@android:color/system_accent1_700",
    "system_secondary_fixed": "@android:color/system_accent2_100",
    "system_secondary_fixed_dim": "@android:color/system_accent2_200",
    "system_on_secondary_fixed": "@android:color/system_accent2_900",
    "system_on_secondary_fixed_variant": "@android:color/system_accent2_700",
    "system_tertiary_fixed": "@android:color/system_accent3_100",
    "system_tertiary_fixed_dim": "@android:color/system_accent3_200",
    "system_on_tertiary_fixed": "@android:color/system_accent3_900",
    "system_on_tertiary_fixed_variant": "@android:color/system_accent3_700",
}

# Material 3 baseline static fallback hex colors for base `res/values/` (API 29-30).
API29_MAP: dict[str, str] = {
    # Accent1 (Primary tones)
    "system_accent1_50": "#fff6edff",
    "system_accent1_100": "#ffeaddff",
    "system_accent1_200": "#ffd0bcff",
    "system_accent1_300": "#ffb69df8",
    "system_accent1_400": "#ff9a82db",
    "system_accent1_500": "#ff7f67be",
    "system_accent1_600": "#ff6750a4",
    "system_accent1_700": "#ff4f378b",
    "system_accent1_800": "#ff381e72",
    "system_accent1_900": "#ff21005d",
    # Accent2 (Secondary tones)
    "system_accent2_100": "#ffe8def8",
    "system_accent2_200": "#ffccc2dc",
    "system_accent2_300": "#ffb0a7c0",
    "system_accent2_400": "#ff958da5",
    "system_accent2_500": "#ff7a7289",
    "system_accent2_600": "#ff625b71",
    "system_accent2_700": "#ff4a4458",
    "system_accent2_800": "#ff332d41",
    # Accent3 (Tertiary tones)
    "system_accent3_100": "#ffffd8e4",
    "system_accent3_200": "#ffefb8c8",
    "system_accent3_600": "#ff7d5260",
    "system_accent3_700": "#ff633b48",
    "system_accent3_800": "#ff492532",
    # Neutral1
    "system_neutral1_10": "#fffef7ff",
    "system_neutral1_900": "#ff1d1b20",
    # Light M3 baseline roles
    "system_primary_light": "#ff6750a4",
    "system_on_primary_light": "#ffffffff",
    "system_primary_container_light": "#ffeaddff",
    "system_on_primary_container_light": "#ff21005d",
    "system_secondary_light": "#ff625b71",
    "system_on_secondary_light": "#ffffffff",
    "system_secondary_container_light": "#ffe8def8",
    "system_on_secondary_container_light": "#ff1d192b",
    "system_tertiary_light": "#ff7d5260",
    "system_on_tertiary_light": "#ffffffff",
    "system_tertiary_container_light": "#ffffd8e4",
    "system_on_tertiary_container_light": "#ff31111d",
    "system_background_light": "#fffef7ff",
    "system_on_background_light": "#ff1d1b20",
    "system_surface_light": "#fffef7ff",
    "system_on_surface_light": "#ff1d1b20",
    "system_surface_variant_light": "#ffe7e0ec",
    "system_on_surface_variant_light": "#ff49454f",
    "system_outline_light": "#ff79747e",
    "system_outline_variant_light": "#ffcac4d0",
    "system_surface_bright_light": "#fffef7ff",
    "system_surface_dim_light": "#ffded8e1",
    "system_surface_container_lowest_light": "#ffffffff",
    "system_surface_container_low_light": "#fff7f2fa",
    "system_surface_container_light": "#fff3edf7",
    "system_surface_container_high_light": "#ffece6f0",
    "system_surface_container_highest_light": "#ffe6e0e9",
    "system_error_light": "#ffb3261e",
    "system_on_error_light": "#ffffffff",
    "system_error_container_light": "#fff9dedc",
    "system_on_error_container_light": "#ff410e0b",
    # Dark M3 baseline roles
    "system_primary_dark": "#ffd0bcff",
    "system_on_primary_dark": "#ff381e72",
    "system_primary_container_dark": "#ff4f378b",
    "system_on_primary_container_dark": "#ffeaddff",
    "system_secondary_dark": "#ffccc2dc",
    "system_on_secondary_dark": "#ff332d41",
    "system_secondary_container_dark": "#ff4a4458",
    "system_on_secondary_container_dark": "#ffe8def8",
    "system_tertiary_dark": "#ffefb8c8",
    "system_on_tertiary_dark": "#ff492532",
    "system_tertiary_container_dark": "#ff633b48",
    "system_on_tertiary_container_dark": "#ffffd8e4",
    "system_background_dark": "#ff141218",
    "system_on_background_dark": "#ffe6e0e9",
    "system_surface_dark": "#ff141218",
    "system_on_surface_dark": "#ffe6e0e9",
    "system_surface_variant_dark": "#ff49454f",
    "system_on_surface_variant_dark": "#ffcac4d0",
    "system_outline_dark": "#ff938f99",
    "system_outline_variant_dark": "#ff49454f",
    "system_surface_bright_dark": "#ff3b383e",
    "system_surface_dim_dark": "#ff141218",
    "system_surface_container_lowest_dark": "#ff0f0d13",
    "system_surface_container_low_dark": "#ff1d1b20",
    "system_surface_container_dark": "#ff211f26",
    "system_surface_container_high_dark": "#ff2b2930",
    "system_surface_container_highest_dark": "#ff36343b",
    "system_error_dark": "#fff2b8b5",
    "system_on_error_dark": "#ff601410",
    "system_error_container_dark": "#ff8c1d18",
    "system_on_error_container_dark": "#fff9dedc",
    # Fixed roles
    "system_primary_fixed": "#ffeaddff",
    "system_primary_fixed_dim": "#ffd0bcff",
    "system_on_primary_fixed": "#ff21005d",
    "system_on_primary_fixed_variant": "#ff4f378b",
    "system_secondary_fixed": "#ffe8def8",
    "system_secondary_fixed_dim": "#ffccc2dc",
    "system_on_secondary_fixed": "#ff1d192b",
    "system_on_secondary_fixed_variant": "#ff4a4458",
    "system_tertiary_fixed": "#ffffd8e4",
    "system_tertiary_fixed_dim": "#ffefb8c8",
    "system_on_tertiary_fixed": "#ff31111d",
    "system_on_tertiary_fixed_variant": "#ff633b48",
}

SYS_REF_RE = re.compile(r"@(?:\*android|android):color/(system_[a-zA-Z0-9_]+)")


def _sub_refs(text: str, mapping: dict[str, str], strict: bool) -> str:
    def repl(m: re.Match[str]) -> str:
        name = m.group(1)
        if name in mapping:
            return mapping[name]
        if strict:
            raise KeyError(f"Unmapped @android:color/{name}")
        return m.group(0)
    return SYS_REF_RE.sub(repl, text)


def apply(tree: Path, log=print) -> list[str]:
    tree = Path(tree)
    colors_p = tree / "res/values/colors.xml"
    styles_p = tree / "res/values/styles.xml"

    colors_orig = colors_p.read_text(encoding="utf-8")
    styles_orig = styles_p.read_text(encoding="utf-8")

    # Extract original <color> lines that use @android:color/system_* (for -v31 and -v34)
    color_lines_all = [ln for ln in colors_orig.splitlines() if "system_" in ln]
    color_lines_v34 = [
        ln for ln in color_lines_all
        if any(m in API31_MAP for m in SYS_REF_RE.findall(ln))
    ]

    # Extract original <style> blocks in styles.xml that use system_*
    style_blocks_v34 = [
        b for b in re.findall(r"    <style\b[^>]*>.*?</style>", styles_orig, re.S)
        if "system_" in b
    ]

    def wrap_resources(lines: list[str]) -> str:
        return '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n' + "\n".join(lines) + "\n</resources>\n"

    # 1. res/values-v34/: exact original API 34+ tokens
    v34_colors_p = tree / "res/values-v34/colors.xml"
    v34_styles_p = tree / "res/values-v34/styles.xml"
    v34_colors_p.parent.mkdir(parents=True, exist_ok=True)
    v34_colors_p.write_text(wrap_resources(color_lines_v34), encoding="utf-8", newline="\n")
    v34_styles_p.write_text(wrap_resources(style_blocks_v34), encoding="utf-8", newline="\n")

    # 2. res/values-v31/: API 34 tokens mapped to API 31 system_accent/neutral tokens
    v31_colors_p = tree / "res/values-v31/colors.xml"
    v31_styles_p = tree / "res/values-v31/styles.xml"
    v31_colors_p.parent.mkdir(parents=True, exist_ok=True)
    v31_color_lines = [_sub_refs(ln, API31_MAP, strict=False) for ln in color_lines_all]
    v31_style_blocks = [_sub_refs(b, API31_MAP, strict=True) for b in style_blocks_v34]
    v31_colors_p.write_text(wrap_resources(v31_color_lines), encoding="utf-8", newline="\n")
    v31_styles_p.write_text(wrap_resources(v31_style_blocks), encoding="utf-8", newline="\n")

    # 3. res/values/: static M3 baseline hex colors for API 29-30 (zero system_* refs)
    colors_base = _sub_refs(colors_orig, API29_MAP, strict=True)
    styles_base = _sub_refs(styles_orig, API29_MAP, strict=True)
    assert "system_" not in colors_base, "Unconverted system_ in base colors.xml"
    assert "system_" not in styles_base, "Unconverted system_ in base styles.xml"
    colors_p.write_text(colors_base, encoding="utf-8", newline="\n")
    styles_p.write_text(styles_base, encoding="utf-8", newline="\n")

    log(
        f"  repair R7: separated {len(color_lines_all)} system_ colors and "
        f"{len(style_blocks_v34)} dynamic styles into values/ (API29+), "
        f"values-v31/ ({len(color_lines_v34)} mapped), values-v34/ (original)"
    )
    return [
        "res/values/colors.xml",
        "res/values/styles.xml",
        "res/values-v31/colors.xml",
        "res/values-v31/styles.xml",
        "res/values-v34/colors.xml",
        "res/values-v34/styles.xml",
    ]


if __name__ == "__main__":
    import sys
    apply(Path(sys.argv[1]))
