# Agent brief

Copy everything below the line into a new session when continuing this work, or
adapt it for a different target. It is written to be read by an AI agent that has
no prior context.

---

## Your task

You are repairing a prebuilt Android browser APK so that it runs on an Android
version below the one it was compiled for, **without rebuilding Chromium and
without changing the native library**. The artifacts you produce are experimental.
Working directory: the project root that contains `09_SCRIPTS/`, `10_BUILDS/` and
the decoded APK trees.

## Non-negotiable rules

1. **Do not rebuild Chromium.** Work on the decoded APK.
2. **Do not modify the official upstream APKs.** Verify them against
   `SHA256SUMS.txt` before and after.
3. **Do not add a method or method reference to `classes.dex`.** It is at exactly
   65,536 `method_ids`; the DEX format cannot hold more. Helpers go in
   `classes2.dex`, and `classes.dex` call sites may only *lose* references.
4. **Every code change must cite a captured exception, stack trace, native crash
   or scan result.** No speculative edits. If you cannot point at evidence, do not
   patch.
5. **Do not weaken** sandboxing, site isolation, certificate validation, signature
   verification or the config certificate pin.
6. **Do not install experimental builds on a physical device** without permission.
7. **Do not trust a build because it installed.** Run the checks.

## Established facts (do not re-investigate)

* The root cause of the startup crash is `minSdkVersion 34` at build time: R8
  constant-folded every `Build.VERSION.SDK_INT >= 32/33/34` guard, leaving
  unconditional calls to those methods. On the target they throw
  `NoSuchMethodError` during `Application.attachBaseContext`, reported as
  "keeps stopping".
* A scan of the DEX against `android.jar` found 235 such method references
  (3 × API 32, 82 × API 33, 150 × API 34).
* `classes.dex` = 65,536 `method_ids`, `classes2.dex` = 18,245, `webapk8.dex` = 105.
* Moving a helper definition to `classes2.dex` without rewriting its call sites
  does **not** reduce `classes.dex`; the reference stays. Only rewriting the call
  site helps.
* No class in `classes.dex` is referenced exclusively from `classes2.dex`, so
  class relocation cannot free space.
* The native library is byte-identical to upstream and must stay that way.
* The config certificate pin is enforced; retargeting it is a string-constant
  change, which costs no `method_ids`.

## Method

* Redirect call sites: `invoke-*` → `invoke-static {same registers}, Luv/repair/X;->mNN(...)`,
  receiver becomes `p0`. Preserve `.locals` and result type.
* Helper body: `sget v0, Landroid/os/Build$VERSION;->SDK_INT:I` then
  `if-ge v0, <threshold>, :real` for the platform call,
  `if-lt v0, <threshold>, :old` for a type-correct default.
* **Register width:** `long`/`double` parameters take two registers. Always emit
  `invoke-<op>/range {p0 .. pN}` with N = word count − 1, and `invoke-static {}`
  for zero arguments.
* **Thresholds come from `android.jar`**, per method, not from an assumption.
* For `new-instance` / `check-cast` / interface implementation, use a block guard
  (`if-lt` around the whole construct-and-use sequence), not a call helper.

## Order of work

1. Confirm the DEX budget and the current crash.
2. Fix the crash chain one exception at a time until the process survives, with a
   rebuild and a launch test per round.
3. Once startup is clean, run the bulk pass so remaining references are handled in
   one build.
4. Validate generated helpers (`check_apiguard.py`) before installing.
5. Test rendering, menu, settings and config ruleset on the lowest target API, then
   regression-test the highest supported API.
6. Build the deliverable architecture last, and verify signature, alignment, DEX
   budget and native-library identity.

## Traps that will cost you hours

* `if-ge`/`if-lt` inversion. The tell: the crash frame is the helper itself.
* One register per *parameter* instead of per *word*. The tell:
  `VerifyError: Rejecting invocation, expected N argument registers`.
* Build logs are block-buffered: an empty log is not a failed build. Watch the APK
  mtime.
* Two different `adb` binaries on `PATH` kill the server mid-install.
* An emulator that advertises the wrong ABI will install your ARM64 APK and crash
  inside translated native code. That is not a product failure.
* A "guarded" helper that still contains an unguarded call to the same API.

## Reporting

State what you ran and on what: static checks, emulator runs (API level,
architecture), hardware runs (device, version). Never describe a static check as a
runtime test, or an emulator run as a device result.
