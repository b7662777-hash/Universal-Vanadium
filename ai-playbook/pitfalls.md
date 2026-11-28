# Pitfalls

Each entry is a mistake that actually happened in this project, what it looked like,
and the rule that prevents it.

## 1. Inverted branch sense in a generated helper

**Happened twice.** The helper was supposed to call the platform method only on new
enough devices, but branched to the platform path when the device was too old —
performing the call it was meant to guard.

**Looks like:** the crash's top frame is the helper itself (`uv.repair.ApiCompat`,
`uv.repair.DisplayCompat`), not the caller.

**Rule:** `if-ge sdk, threshold, :real` reaches the platform call; `if-lt sdk,
threshold, :old` reaches the fallback. When a crash frame is inside a helper, suspect
the branch before the call site.

## 2. One register per parameter instead of per word

A `long` or `double` occupies two register slots. The first generator emitted
`{p0}` for a `(J)` helper, which is half a value.

**Looks like:** `VerifyError: Rejecting invocation, expected N argument registers,
method signature has N+1 or more`.

**Rule:** compute word width (2 for J/D, 1 otherwise) and always emit
`invoke-<op>/range {p0 .. pW-1}`; use `invoke-static {}` for zero arguments. Validate
with `check_apiguard.py` before every install.

## 3. Adding a helper without moving the call site

The documented fix was "move the helpers to `classes2.dex`". It does not work: the
call sites remain in `classes.dex` and still need `method_id` entries, so the count
does not drop.

**Looks like:** `Unsigned short value out of range: 65537` after a fix that was
supposed to create room.

**Rule:** a `method_ids` table counts references, not definitions. To reduce the
first DEX you must either remove the reference (inline a constant) or move the
reference (rewrite the call site to target the helper).

## 4. Treating a repack as the whole job

Repacking the APK with a lower `minSdkVersion` installs fine and crashes immediately,
because the manifest is not where the guards were lost.

**Rule:** the guards were removed by R8 at build time. They exist nowhere in the
binary and must be re-created.

## 5. Believing the config certificate theory

An early hypothesis was that the configuration APK's certificate was being rejected.
It was disproved with a positive artefact (ruleset written, 9,091,424 bytes) and a
negative control (a re-signed config still rejected).

**Rule:** before changing a trust anchor, prove the current one is the failure. A
pin that rejects the wrong signer is working, not broken.

## 6. Trusting a buffered build log

The build writes progress to stdout, which is block-buffered when redirected. Logs
stayed at 0 bytes for minutes; a 0-byte log was repeatedly read as "build failed".

**Rule:** judge progress by the output APK's mtime. A completed build changes it.

## 7. Mixing two `adb` binaries

`adb` on `PATH` was v1.0.31 from one directory; the SDK had another version. Using
both killed the server mid-install and produced install failures that looked like
signature problems.

**Rule:** use one absolute path to `adb` for the whole session.

## 8. Reading a translated-emulator crash as a product defect

An x86_64 AVD advertising ARM64 through `libndk` installed the ARM64 APK and then
SIGSEGV'd inside translated `libchrome.so` at `+0x65d95ac`.

**Rule:** an emulator can only prove DEX/framework compatibility. Native code must be
tested on its real architecture.

## 9. Guarding a `new-instance` with a call helper

A constructor call fails at `new-instance` (`NoClassDefFoundError`) before any method
of the new object exists. Redirecting `<init>` cannot help.

**Rule:** class loads, `check-cast` and interface implementations need a block guard
around the whole construct-and-use sequence.

## 10. Blanket-guarding at the highest API

Guarding every reference at 34 would disable features that API 31–33 actually
support (85 of the 235 references are API 32/33).

**Rule:** derive each threshold per method from `android.jar`.

## 11. Stale hashes in the documentation

Two reports quoted hashes of builds that had been rebuilt afterwards; the ARM64
figure in the main status report predated the final patch.

**Rule:** when an artifact is rebuilt, update every document that quotes its hash in
the same change. Measurements beat memories.

## 12. Installing before validating

The generator produced a class the verifier rejected. The APK installed, the crash
looked like a compatibility problem, and the actual cause was the code generator.

**Rule:** `check_apiguard.py` is a gate, not a suggestion. Run it between build and
install.

## 13. Assuming an untested version works

The patch set targets API 29–34, but runtime verification exists only for 31 and 34.
API 33 in particular takes *different* branch paths (its methods are guarded at 33),
so it is not covered by the 31 and 34 runs.

**Rule:** "structurally supported" and "tested" are different claims. Never let the
first become the second in a document.
