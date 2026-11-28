# DEX compatibility and the 65,536 method-ID ceiling

## 1. What the ceiling is

A DEX file stores its method references in `method_ids`, a fixed-size table addressed by a 16-bit index. The format therefore cannot describe more than 65,536 distinct method references — defined methods and referenced methods share the same table. Multi-DEX builds work around this by splitting into `classes.dex`, `classes2.dex`, and so on, each with its own table.

The first DEX file of the official Vanadium browser is at exactly 65,536.

```
classes.dex     method_ids: 65536   (limit)
classes2.dex    method_ids: 18245   (after the repairs; ~47k free)
webapk8.dex     method_ids:   105
```

There is no partial workaround. Apktool's assembler refuses with:

```
Unsigned short value out of range: 65537
```

## 2. Why the obvious fix does not work

The first documented fix was: *move the two new helper methods into a new class in `smali_classes2`, so they are defined in the second DEX.*

Measured result: **still 65,537.**

The reason is that the table counts *references*, not definitions. Moving the definition to `classes2.dex` while the call sites stay in `classes.dex` leaves those call sites needing `method_id` entries for the moved methods. The definitions leave, the references stay, and the net change is zero.

| Design | Δ `classes.dex` | Outcome |
|---|---:|---|
| Helpers defined next to their call sites | +2 | overflow |
| Helpers moved to `classes2.dex`, call sites unchanged | +2 | overflow |
| One helper, version logic inlined at the call site | +1 | overflow |
| String-only substitution (no new methods) | 0 | fits |
| Helpers in `classes2.dex` **with call sites rewritten** | ≤ 0 | fits |

The last row is the design the project uses. The call site no longer references the platform method at all; it references the helper, which lives in `classes2.dex`. `classes.dex` loses an entry for every redirected call.

## 3. Class relocation was also tested

The other tempting idea is to move a whole class out of `classes.dex` to free its method entries. The analysis checked all 18,725 classes defined there and asked: is this class referenced *only* from `classes2.dex`?

Answer: none.

Every candidate has at least one inbound reference from `classes.dex`, so moving it leaves a `method_id` behind for each of its members that is referenced back. The scripts that produced this result are `analysis/dex_relocation_analysis.py`, `dex_relocation_candidates.py`, `dex_relocation_net.py` and `dex_leaf_classes.py`.

## 4. The two safe directions

**Remove a reference.** Replacing `android.os.Process.isSdkSandbox()` with `const/4 v0, 0x0` drops one entry (65,536 → 65,535). This is only correct when the value is knowable — a browser process is never an SDK sandbox, so `false` is right on every API level. Three call sites use this fix.

**Move a reference.** Rewrite the call site to target a helper in `classes2.dex`. The platform method's ID leaves `classes.dex`; the helper's ID is needed only where the helper is defined and called, which is `classes2.dex`. 399 call sites use this.

Both directions keep `classes.dex` at or under the ceiling. Neither direction is available for a `new-instance` of a missing class, which is why those 20 sites need a different treatment entirely.

## 5. Why not just add a third DEX?

Because the ceiling that matters is not "number of DEX files" but "references in the first one". Splitting the browser's own code across more DEX files would require re-engineering class placement, breaking the correspondence with upstream, and re-verifying 18,700 classes. It also would not help the class-relocation problem above. Keeping the near-full `classes.dex` byte-close to upstream and putting new code in the DEX that has room is the smaller, auditable change.

## 6. Verifying the budget

Static verification is cheap and should be run after any patch that touches smali:

```bash
# method_ids per DEX, via apkanalyzer
apkanalyzer dex packages --files classes.dex classes2.dex
```

The project also carries `scripts/analysis/dex_budget_analysis.py`, which reports the budget impact of each substitution design. It has no command-line arguments: it reads the workspace paths defined at the top of the file, so it needs editing before use elsewhere.

The build pipeline performs the check itself and aborts before assembling if the first DEX exceeds the limit.

## 7. What this constraint cost the design

Two things that would otherwise have been simpler were made harder:

* **No convenience wrappers.** A helper that wraps a platform call for readability is a luxury this project cannot afford in `classes.dex`; every new method had to be justified and placed deliberately.
* **No inlined compatibility logic at call sites.** Inlining would have been the most local fix, but it grows code without removing references, so it cannot be used to clear a crowded DEX.

The upside is that the resulting patch set is unusually explicit: every compatibility decision is a named helper with a visible threshold, rather than a scattered set of inline conditionals.
