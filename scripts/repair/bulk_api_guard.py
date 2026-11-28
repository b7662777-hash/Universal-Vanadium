#!/usr/bin/env python3
"""Bulk-rewrite every invoke of an Android API 32/33/34 method that the APK calls.

Why this exists
---------------
The experimental APK was compiled with minSdk=34, so R8 constant-folded
`Build.VERSION.SDK_INT >= 32/33/34` guards away.  Every surviving call to a
newer platform method therefore executes unconditionally and throws
`java.lang.NoSuchMethodError` (or `NoClassDefFoundError`) on Android 10-13.

Patching one crash per rebuild costs a full apktool pass each time, so this
module patches *all* of them at once:

  * every `invoke-virtual|interface|static` whose target is a method that does
    not exist on the target SDK is redirected to a generated static helper with
    the *same* argument register list (the receiver simply becomes the first
    parameter) - so no method's register layout, code size accounting or
    `.locals` changes;
  * each helper holds the real call behind `if-ge sdk, <min_api>, :real` and
    returns a type-correct default (null / 0 / 0.0f / void) below that level.

Helpers live in classes2.dex, which has ~47k free method_ids.  classes.dex only
ever *loses* method references, so its 65,536 limit is never endangered.

Constructors (`invoke-direct ...-><init>`) cannot be redirected this way (the
caller's `new-instance` would still fail), so they are reported, not patched.
"""

from __future__ import annotations

import re
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "analysis"))

from dex_api_method_scan import class_methods  # noqa: E402

SDK_PLATFORMS = Path("C:/Android/Sdk/platforms")
LEVELS = [31, 32, 33, 34, 36]
TARGET_LEVEL = 32                      # device floor we must survive (Android 12)
HELPER_CLASS = "Luv/repair/ApiGuard;"
HELPER_FILE = "smali_classes2/uv/repair/ApiGuard.smali"

# Handled by dedicated compat classes (R8 OverlayTransformCompat,
# R10 ContrastChangeCompat, R11 LocaleManagerCompat) because ART verifier
# rejects classes referencing missing framework classes/interfaces/casts before SDK_INT runs.
ALREADY_REPAIRED = {
    "Landroid/view/AttachedSurfaceControl;->addOnBufferTransformHintChangedListener(Landroid/view/AttachedSurfaceControl$OnBufferTransformHintChangedListener;)V",
    "Landroid/view/AttachedSurfaceControl;->removeOnBufferTransformHintChangedListener(Landroid/view/AttachedSurfaceControl$OnBufferTransformHintChangedListener;)V",
    "Landroid/app/UiModeManager;->addContrastChangeListener(Ljava/util/concurrent/Executor;Landroid/app/UiModeManager$ContrastChangeListener;)V",
    "Landroid/app/UiModeManager;->removeContrastChangeListener(Landroid/app/UiModeManager$ContrastChangeListener;)V",
    "Landroid/app/LocaleManager;->getApplicationLocales()Landroid/os/LocaleList;",
    "Landroid/app/LocaleManager;->getSystemLocales()Landroid/os/LocaleList;",
    "Landroid/app/LocaleManager;->setApplicationLocales(Landroid/os/LocaleList;)V",
    "Landroid/view/inputmethod/EditorInfo;->setSupportedHandwritingGestures(Ljava/util/List;)V",
    "Landroid/view/inputmethod/EditorInfo;->setSupportedHandwritingGesturePreviews(Ljava/util/Set;)V",
    "Landroid/animation/ValueAnimator;->registerDurationScaleChangeListener(Landroid/animation/ValueAnimator$DurationScaleChangeListener;)Z",
    "Landroid/animation/ValueAnimator;->unregisterDurationScaleChangeListener(Landroid/animation/ValueAnimator$DurationScaleChangeListener;)Z",
}

INVOKE_RE = re.compile(
    r"^(?P<ind>[ \t]*)"
    r"(?P<op>invoke-virtual|invoke-interface|invoke-static|invoke-direct|invoke-super)"
    r"(?P<range>/range)?[ \t]+"
    r"(?P<regs>\{[^}]*\}),[ \t]+"
    r"(?P<cls>L[^;\s]+;)->(?P<name>[^(\s]+)(?P<desc>\([^)]*\)[^ \r\n]+)[ \t]*$"
)


# ------------------------------------------------------------------ API levels
def _jar_members(jar: Path, cls: str, cache: dict) -> set[str] | None:
    key = (str(jar), cls)
    if key not in cache:
        try:
            with zipfile.ZipFile(jar) as z:
                r = class_methods(z.read(cls[1:-1] + ".class"))
            cache[key] = r[1] if r else None
        except (KeyError, FileNotFoundError, zipfile.BadZipFile, OSError):
            cache[key] = None
    return cache[key]


def min_api_of(ref: str, cache: dict) -> int | None:
    """Lowest installed platform level that declares this method, else None."""
    cls, rest = ref.split("->", 1)
    for lvl in LEVELS:
        members = _jar_members(SDK_PLATFORMS / f"android-{lvl}" / "android.jar", cls, cache)
        if members and rest in members:
            return lvl
    return None


# ------------------------------------------------------------------ descriptor
def split_desc(desc: str) -> tuple[list[str], str]:
    params, ret = desc[1:].split(")", 1)
    out: list[str] = []
    i = 0
    while i < len(params):
        j = i
        while params[j] == "[":
            j += 1
        if params[j] == "L":
            j = params.index(";", j) + 1
        else:
            j += 1
        out.append(params[i:j])
        i = j
    return out, ret


def _move_result(ret: str) -> list[str]:
    if ret == "V":
        return []
    if ret in ("J", "D"):
        return ["move-result-wide v0", "return-wide v0"]
    if ret in ("Z", "B", "S", "C", "I", "F"):
        return ["move-result v0", "return v0"]
    return ["move-result-object v0", "return-object v0"]


def _default_return(ret: str) -> list[str]:
    if ret == "V":
        return ["return-void"]
    if ret in ("J", "D"):
        return ["const-wide/16 v0, 0x0", "return-wide v0"]
    if ret in ("Z", "B", "S", "C", "I", "F"):
        return ["const/4 v0, 0x0", "return v0"]
    return ["const/4 v0, 0x0", "return-object v0"]


def build_helper(idx: int, ref: str, lvl: int, op: str) -> tuple[str, str]:
    """Return (method text, helper descriptor).

    `op` is the original invoke opcode (invoke-virtual / invoke-interface /
    invoke-static); the receiver keeps the same dispatch kind inside the helper,
    because invoke-virtual on an interface method fails verification.
    """
    cls, rest = ref.split("->", 1)
    name, desc = rest.split("(", 1)
    desc = "(" + desc
    params, ret = split_desc(desc)
    is_static = op == "invoke-static"

    arg_types = params if is_static else [cls] + params
    # pN is a *register* index: long/double parameters occupy two registers, so
    # the k-th parameter is NOT p<k>.  (Getting this wrong yields
    # VerifyError: "expected N argument registers, method signature has N+...")
    # The argument registers of a static helper are always contiguous from p0,
    # so the range form is correct for every width -- including a single word.
    # Listing one register per *parameter* instead is what caused
    # `invoke-static {p0}, ...->of(J)`: a long needs two registers, and the
    # verifier rejects the short list.
    width = 0
    for t in arg_types:
        width += 2 if t in ("J", "D") else 1
    if width == 0:                      # static target, no parameters
        call = [f"{op} {{}}, {ref}"]
    else:
        call = [f"{op}/range {{p0 .. p{width - 1}}}, {ref}"]
    real = call + _move_result(ret)

    hname = f"m{idx}"
    hdesc = desc if is_static else "(" + cls + "".join(params) + ")" + ret

    # Jump to :old ONLY when SDK_INT < min_api (if-lt); fall through to real call when SDK_INT >= min_api.
    body = [f".method public static {hname}{hdesc}", "    .locals 2", "",
            "    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I", "",
            f"    const/16 v1, 0x{lvl:x}", "",
            f"    if-lt v0, v1, :old{idx}", ""]
    body += ["    " + ln for ln in real]
    body += ["", f"    :old{idx}"]
    body += ["    " + ln for ln in _default_return(ret)]
    body += [".end method", ""]
    return "\n".join(body) + "\n", hdesc


# ----------------------------------------------------------------------- apply
def apply(tree: Path, missing: list[str], log=print) -> list[str]:
    tree = Path(tree)
    cache: dict = {}

    target_levels: dict[str, int] = {}
    unresolved: list[str] = []
    for ref in missing:
        if ref in ALREADY_REPAIRED:
            continue
        lvl = min_api_of(ref, cache)
        if lvl is None or lvl <= 31:
            unresolved.append(ref)
            continue
        target_levels[ref] = lvl

    # pass 1 - which (ref, invoke-op) pairs occur, and in which files
    sites: dict[tuple[str, str], int] = defaultdict(int)
    files: dict[Path, str] = {}
    ctor_sites: dict[str, int] = defaultdict(int)
    for sub in ("smali", "smali_classes2"):
        for fp in sorted((tree / sub).rglob("*.smali")):
            if fp.relative_to(tree).as_posix().startswith("smali_classes2/uv/repair/"):
                continue
            text = fp.read_text(encoding="utf-8")
            hit = False
            for line in text.splitlines():
                m = INVOKE_RE.match(line)
                if not m:
                    continue
                ref = m["cls"] + "->" + m["name"] + m["desc"]
                if ref not in target_levels:
                    continue
                if m["op"] in ("invoke-direct", "invoke-super"):
                    ctor_sites[ref] += 1
                    continue
                sites[(ref, m["op"])] += 1
                hit = True
            if hit:
                files[fp] = text

    # pass 2 - generate exactly the helpers that are used
    helper_body: list[str] = []
    mapping: dict[tuple[str, str], str] = {}
    for idx, ((ref, op), _n) in enumerate(sorted(sites.items())):
        text, hdesc = build_helper(idx, ref, target_levels[ref], op)
        helper_body.append(text)
        mapping[(ref, op)] = f"{HELPER_CLASS}->m{idx}{hdesc}"

    # pass 3 - rewrite the call sites
    patched_files: list[str] = []
    total_sites = 0
    for fp, text in files.items():
        out = []
        changed = False
        for line in text.splitlines():
            m = INVOKE_RE.match(line)
            if m:
                ref = m["cls"] + "->" + m["name"] + m["desc"]
                key = (ref, m["op"])
                if ref in target_levels and m["op"] not in ("invoke-direct", "invoke-super"):
                    new = f"{m['ind']}invoke-static{m['range'] or ''} {m['regs']}, {mapping[key]}"
                    out.append(new)
                    changed = True
                    total_sites += 1
                    continue
            out.append(line)
        if changed:
            fp.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
            patched_files.append(fp.relative_to(tree).as_posix())

    hfp = tree / HELPER_FILE
    hfp.parent.mkdir(parents=True, exist_ok=True)
    header = ("# Generated by 09_SCRIPTS/repair/bulk_api_guard.py - do not edit.\n"
              "# Guards every Android API 32/33/34 method the APK calls unguarded.\n"
              ".class public final Luv/repair/ApiGuard;\n"
              ".super Ljava/lang/Object;\n\n")
    hfp.write_text(header + "\n".join(helper_body), encoding="utf-8", newline="\n")

    log(f"  repair R6: bulk API guards: {len(mapping)} helpers, "
        f"{total_sites} call sites in {len(patched_files)} files")
    if ctor_sites:
        log(f"    constructors of newer classes left alone: {len(ctor_sites)}")
        for ref, n in sorted(ctor_sites.items()):
            log(f"      {ref}  x{n}")
    if unresolved:
        log(f"    unresolvable refs (not in any installed android.jar): {len(unresolved)}")
        for ref in unresolved[:8]:
            log(f"      {ref}")
    return patched_files + [HELPER_FILE]


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", required=True, type=Path)
    ap.add_argument("--missing", required=True, type=Path,
                    help="file with one method ref per line, as printed by dex_api_method_scan.py")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    refs = [ln.strip() for ln in a.missing.read_text(encoding="utf-8").splitlines()
            if ln.strip().startswith("L") and "->" in ln]
    print(f"refs to consider: {len(refs)}")
    cache: dict = {}
    for r in refs:
        lvl = min_api_of(r, cache)
        print(f"  {lvl if lvl else '??'}  {r}")
    if not a.dry_run:
        apply(a.tree, refs)
