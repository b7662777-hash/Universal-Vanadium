# APK engineering

How the repair works at the level of smali, and why it has this particular shape.

## 1. Constraints that decide the design

Four constraints, in order of how much they limit the solution.

**(a) `classes.dex` is full.** It contains exactly 65,536 `method_ids`, the maximum a `uint16`-indexed table can hold. A `method_ids` table is the union of methods *defined in* and *referenced from* that DEX. Any repair that adds a reference there cannot be assembled:

```
apktool: Unsigned short value out of range: 65537
```

**(b) The native engine stays.** No native code is rebuilt, so every fix must be expressible in the Java/DEX layer or in resources.

**(c) A call site cannot change its register layout.** Adding `.locals`, moving values into new registers or introducing temporaries invalidates the verifier's view of register types at that point and, in practice, breaks the method. The replacement call must have the same registers, in the same order, as the original.

**(d) Fixes must be evidence-driven.** The project rule is that no guard is added without a captured crash or a mechanical scan result identifying the reference. There are no speculative patches.

## 2. The chosen mechanism: redirection with identical shape

An original call:

```smali
invoke-virtual {v0, v1}, Landroid/view/Display;->getHdrSdrRatio()F
move-result v2
```

becomes:

```smali
invoke-static {v0}, Luv/repair/ApiGuard;->m17(Landroid/view/Display;)F
move-result v2
```

The receiver becomes `p0` in the helper. The caller keeps the same registers, the same `.locals`, and the same result type. The helper is:

```smali
.method public static m17(Landroid/view/Display;)F
    .locals 2

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I
    const/16 v1, 0x22            # 34
    if-ge v0, v1, :old           # sdk < 34 -> fallback

    invoke-virtual {p0}, Landroid/view/Display;->getHdrSdrRatio()F
    move-result v0
    return v0

    :old
    const/4 v0, 0x0
    return v0
.end method
```

Three properties of this pattern are load-bearing:

* **Branch sense.** `if-ge sdk, threshold, :real` reaches the platform call; `if-lt sdk, threshold, :old` reaches the fallback. This was inverted twice during development, and the tell is unmistakable: the crash's top frame is the helper itself, not the caller.
* **Register width.** A `long` or `double` parameter occupies two register slots. The helper's arguments are contiguous from `p0`, so the invoke must be `invoke-<op>/range {p0 .. pN}` where `N` is the *word* count minus one — not the parameter count minus one. Getting this wrong produces `VerifyError: Rejecting invocation, expected 16 argument registers, method signature has 17 or more`.
* **Type-correct defaults.** `null` for references, `0` for integers and booleans, `0.0f`/`0.0` for floats and doubles, plain `return-void` for `void`. A wrong default is a verifier error, not a runtime error, which is at least easy to find.

## 3. Where the thresholds come from

The generator does not assume API 34 for everything. For each referenced method it opens the installed `android.jar` files (`android-31`, `-32`, `-33`, `-34`, ...) and finds the first level at which the member exists. The resulting distribution across the 235 references was 3 × API 32, 82 × API 33, 150 × API 34.

This matters for correctness on Android 12 and 13: blanket-guarding an API 33 method at 34 would disable behaviour that those devices support.

## 4. The DEX budget arithmetic

| DEX | method_ids | Notes |
|---|---:|---|
| `classes.dex` | 65,536 | at the ceiling; every repair here removes or preserves references |
| `classes2.dex` | 18,245 | 200 helpers plus their support classes live here |
| `webapk8.dex` | 105 | untouched |

Two operations were measured and rejected before the design settled:

* **Moving helper definitions out of `classes.dex`.** Falsified: call sites left behind still need `method_ids` entries, so the net change is zero or positive.
* **Relocating a class out of `classes.dex`.** Tested across all 18,725 classes defined there: none is referenced exclusively from `classes2.dex`, so every candidate leaves at least one inbound reference behind.

The two safe operations are:

* **Removing a reference**, which is what the inline-constant fixes do (`Process.isSdkSandbox()` → `const/4`, 65,536 → 65,535).
* **Moving a reference**, where the call site is rewritten to target a helper in `classes2.dex` — the target method's ID disappears from `classes.dex` and the helper's ID is only needed in `classes2.dex`.

## 5. Block guards

Some sites cannot be redirected because the failure precedes any call:

```smali
new-instance v1, Landroid/app/TaskDescription$Builder;
invoke-direct {v1}, Landroid/app/TaskDescription$Builder;-><init>()V
```

On API 31 the `new-instance` throws `NoClassDefFoundError`. The fix is a block guard around the whole construct-and-use sequence:

```smali
sget v0, Landroid/os/Build$VERSION;->SDK_INT:I
const/16 v2, 0x22
if-lt v0, v2, :real

# fallback: use null / a pre-existing value, skip the block
goto :done

:real
new-instance v1, Landroid/app/TaskDescription$Builder;
...
:done
```

Twenty such sites exist and are **not** guarded, because no crash has named one yet. A guard added without evidence risks changing a code path that nobody has exercised. They are listed in [`known-limitations.md`](known-limitations.md), and the pattern above is the template for fixing one when a trace appears.

## 6. Resources

Upstream's `values/` set was produced at compile SDK 37 and refers to Material 3 dynamic tokens (`@android:color/system_primary_light` and 104 siblings) that only resolve from API 31, plus two dynamic styles that need API 34. apktool will build such resources, but the platform fails to resolve them at runtime on older versions.

The repair splits them:

| Directory | Content |
|---|---|
| `values/` | baseline definitions for API 29–30 (static fallbacks) |
| `values-v31/` | 80 mapped `system_*` tokens for API 31–33 |
| `values-v34/` | dynamic-colour styles for API 34+ |

The upstream look is preserved on API 31+; older versions get a defined static palette instead of a resolution failure.

## 7. What the pipeline guarantees

Every build re-checks, and fails on violation:

1. `classes.dex` `method_ids` ≤ 65,536 (and reports the exact count).
2. Each generated helper's invoke matches its target descriptor's register width (`scripts/analysis/check_apiguard.py`).
3. `libchrome.so` is byte-identical to the upstream APK's copy, per architecture.
4. The APK verifies under apksigner with the expected certificate.
5. `zipalign -P 16` is clean.
6. The DEX files inside the assembled APK match the ones in the build tree.

What the pipeline does **not** guarantee: that the guards are semantically correct for every site. It guarantees they are structurally legal, use the right threshold, and return a type-correct default. Whether returning `0` instead of throwing is the right behaviour for a given call is a judgement recorded per patch in [`../patches/README.md`](../patches/README.md).

## 8. Cost and reproducibility

A full ARM64 rebuild takes roughly 5–9 minutes on the development machine: decoding and re-encoding about 18,700 classes plus about 8,000 resources. When only generated smali changes, `scripts/repair/assemble_from_tree.py` skips the re-decode and re-packs the existing tree in well under two minutes.

The transformation is reproducible in the sense that the patches and scripts fully describe it. Bit-identical output is not reproducible without the same upstream APK and the same signing key, and the project does not claim otherwise.
