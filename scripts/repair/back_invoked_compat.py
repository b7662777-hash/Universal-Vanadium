#!/usr/bin/env python3
"""Guard AndroidX BackEvent / OnBackAnimationCallback registration (API 34+) in n03.c.

When compiled with minSdk=34, R8 constant-folded AndroidX's SDK_INT guard in
n03.c (ComponentActivity's ON_CREATE lifecycle observer calling
getOnBackInvokedDispatcher() -> Lvfa;->e). On API 31-33, vfa.e instantiates
Lifa/Llfa (subclasses of Lkfa, which references Ljfa implementing API-34
android.window.OnBackAnimationCallback) and throws NoClassDefFoundError.

Fix (DEX-safe: field-ref SDK_INT check only, zero new method_ids):
  Gate the OnBackInvokedDispatcher block in smali/n03.smali behind
  Build.VERSION.SDK_INT >= 34 (0x22).
"""

from __future__ import annotations

from pathlib import Path

CHANGED = ["smali/n03.smali", "smali/vfa.smali"]


def apply(tree: Path, log=print) -> list[str]:
    tree = Path(tree)
    n03_p = tree / "smali/n03.smali"
    text = n03_p.read_text(encoding="utf-8")

    old = """.method public final c(Li98;Lz88;)V
    .locals 1

    .line 1
    iget-object p1, p0, Ln03;->r:Lvfa;

    .line 2
    .line 3
    iget-object p0, p0, Ln03;->s:Lw03;

    .line 4
    .line 5
    sget-object v0, Lz88;->ON_CREATE:Lz88;

    .line 6
    .line 7
    if-ne p2, v0, :cond_0"""

    new = """.method public final c(Li98;Lz88;)V
    .locals 2

    .line 1
    iget-object p1, p0, Ln03;->r:Lvfa;

    .line 2
    .line 3
    iget-object p0, p0, Ln03;->s:Lw03;

    .line 4
    .line 5
    sget-object v0, Lz88;->ON_CREATE:Lz88;

    .line 6
    .line 7
    if-ne p2, v0, :cond_0

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x22

    if-lt v0, v1, :cond_0"""

    cnt = text.count(old)
    assert cnt == 1, f"Expected 1 match in n03.smali, found {cnt}"
    n03_p.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")

    vfa_p = tree / "smali/vfa.smali"
    vfa = vfa_p.read_text(encoding="utf-8")
    old_vfa_head = """.method public final e(Landroid/window/OnBackInvokedDispatcher;)V
    .locals 4

    .line 1
    invoke-virtual {p0}, Lvfa;->c()Lsfa;"""
    new_vfa_head = """.method public final e(Landroid/window/OnBackInvokedDispatcher;)V
    .locals 4

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I

    const/16 v1, 0x22

    if-lt v0, v1, :skip_back_anim

    if-eqz p1, :skip_back_anim

    .line 1
    invoke-virtual {p0}, Lvfa;->c()Lsfa;"""
    old_vfa_tail = """    invoke-virtual {p0, v0, v2}, Lpq9;->c(Lkfa;I)V

    .line 32
    .line 33
    .line 34
    return-void
.end method"""
    new_vfa_tail = """    invoke-virtual {p0, v0, v2}, Lpq9;->c(Lkfa;I)V

    .line 32
    .line 33
    .line 34
    :skip_back_anim
    return-void
.end method"""
    assert vfa.count(old_vfa_head) == 1, "Expected 1 vfa.e head"
    assert vfa.count(old_vfa_tail) == 1, "Expected 1 vfa.e tail"
    vfa = vfa.replace(old_vfa_head, new_vfa_head, 1).replace(old_vfa_tail, new_vfa_tail, 1)
    vfa_p.write_text(vfa, encoding="utf-8", newline="\n")

    log("  repair R9: guarded OnBackAnimationCallback registration in n03.smali & vfa.smali (API>=34)")
    return CHANGED


if __name__ == "__main__":
    import sys
    apply(Path(sys.argv[1]))
