# Security model

This document separates what is preserved from upstream, what this port changes, and what cannot be preserved outside GrapheneOS. It deliberately does not claim equivalence with GrapheneOS Vanadium.

## 1. The central fact

Modifying and re-signing a browser APK is a security-relevant act even when the native engine is untouched.

The upstream APK carries an Android signature that binds it to GrapheneOS. This port cannot reuse that signature — it has no access to the key — so the modified APK is signed with a different key. Three consequences follow immediately:

1. Every integrity guarantee that depended on the upstream signature no longer applies to this binary.
2. Users have no cryptographic reason to trust this binary based on its signature. Any trust must come from the hash published with a release, and from reading the patches.
3. Update integrity becomes a property of *this* signing key, not GrapheneOS's.

Point 3 is the most important limitation of the current artifacts, and it is worse than it sounds: the key currently in use is an **Android debug certificate** (`C=US, O=Android, CN=Android Debug`, SHA-256 `8dcbb98f…`). Debug keys exist for development convenience. They are stored without meaningful protection, they are not handled as release secrets, and an APK signed with the same debug identity will be accepted by Android as an update to this package. Anyone who can get a package onto the device can therefore attempt to replace this browser with a modified one.

That is why this project describes its artifacts as experimental test builds. A distribution-quality build would require a dedicated, offline, password-protected release key, published certificate fingerprints, and a documented rotation policy. **No such key exists in this project and none was created.**

## 2. Preserved from upstream

These properties come from the native library and from Chromium's architecture, and are not affected by the Java-layer changes:

| Property | Notes |
|---|---|
| Full Chromium/Vanadium engine | `libchrome.so` is byte-identical to upstream (`18ffa9c8…` for arm64) |
| Forward-edge CFI | compiled in (`is_cfi = true`, `use_cfi_cast = true` in upstream `args.gn`) |
| Stack protection | `-fstack-protector-strong`, `-fstack-clash-protection`, `-ftrivial-auto-var-init=zero` |
| Shadow call stack | enabled for ARM64 |
| RELRO / BIND_NOW / NX stack | present in the ELF program headers |
| 16 KiB page alignment | `zipalign -P 16` applied to the rebuilt APK |
| Strict site isolation, origin-keyed processes | site-per-process and strict origin isolation remain enabled |
| Sandboxed renderers | `SandboxedProcessService0..39`, `isolatedProcess` unchanged in the manifest |
| Certificate validation | untouched; no trust anchors added or removed |
| HTTPS-only mode | upstream default retained |
| De-Googled defaults | no variations, metrics, Glic, or Play-services dependency in the tested flows |
| PartitionAlloc / MiraclePtr heap protections | compiled into the native library |
| Config package certificate pin | still enforced; a mis-signed config is rejected |

These are real properties of the binary. They are also not the whole of the security story.

## 3. Changed by this port

| Change | Security effect |
|---|---|
| Package identity `app.vanadium.browser` → `app.vanadium.universal` | None at the OS level; it isolates this build's data from official Vanadium's |
| Config pin retargeted to the project certificate | The pin still rejects foreign config packages (tested), but it no longer anchors to GrapheneOS. Anyone holding the project key can produce an accepted config package. |
| Config package name string changed | None; required for the retargeted install |
| Re-signing with an Android debug certificate | **Weakens update integrity substantially** (see §1) |
| 200 generated helper classes in `classes2.dex` | New code in the trusted Java layer. It contains no inputs, performs no I/O and is only reachable from rewritten call sites, but it is code that upstream did not audit. |
| API guards returning defaults below a threshold | Behavioural change: on older platforms, a guarded feature returns `null`/`0` instead of failing. Where a security-relevant feature is guarded this way, the effect is *loss of the feature*, not a bypass. |
| Resource overlays for API 29–31 | None |
| `minSdkVersion` 34 → 29 | Allows install on older platforms; does not change any runtime permission or sandbox property |

The most consequential of these, for a user, is the signature. The most consequential for a reviewer is the generated code: 200 helpers written by a generator, inserted into the browser's Java layer.

## 4. Lost, because it is not part of the APK

GrapheneOS provides protections at the operating-system level. An APK cannot carry them to a stock device.

| Control | Why it does not travel |
|---|---|
| `hardened_malloc` | GrapheneOS replaces the system allocator; stock Android uses Scudo (11+) or jemalloc (10). Only the system partition can change that. |
| Kernel/SELinux `execmem` and dynamic-code restriction | Enforced by GrapheneOS kernel policy. Vanadium's seccomp W^X filter engages only when JIT is disabled (`--jitless`); stock Android does not force that, so a user with JIT enabled does not get this layer. |
| Verified Boot attestation and Auditor integration | Requires the GrapheneOS OS, not the app. |
| `CustomOSApis` behaviour | Calls such as `isExecmemBlocked()` or `isMemoryDclRestricted()` return nothing useful on stock Android. The code's fallbacks are used instead. |
| `OTHER_SENSORS` permission | A GrapheneOS platform permission; absent on stock. Sensor blocking falls back to Vanadium's site setting. |
| System WebView hardening | Out of scope: this project adapts the browser APK only. Third-party apps continue to use the OEM's WebView. |

The practical reading: the *browser* keeps most of its hardening; the *device* does not gain GrapheneOS's. A stock device running this browser is a stock device running a hardened browser, not a GrapheneOS device.

## 5. What a user should assume

* The binary's provenance rests on a published SHA-256 and on the patch set in this repository, not on its signature.
* Anyone able to install packages on the device could attempt to substitute a build signed with the same debug identity.
* Site isolation and the renderer sandbox are intact, and are the main thing standing between a malicious page and the rest of the device.
* The GrapheneOS-specific mitigations listed in §4 are absent on stock Android, and no part of this port restores them.
* There is no security-update process. The browser will not receive Chromium security fixes through this project.

## 6. Open security questions

These are recorded rather than answered:

1. **Release key.** What signing identity should a distributable build use, where is it stored, and how are its fingerprints published? Not decided.
2. **Binary redistribution.** Redistributing a modified Chromium/Vanadium binary raises licensing and trust questions that this project has not resolved; see [`licensing-and-attribution.md`](licensing-and-attribution.md).
3. **Config trust model.** The pin now anchors to the project key. If the project key is the debug identity, the pin's value is limited to preventing accidental cross-installation, not preventing a determined attacker.
4. **Default JIT posture.** Vanadium's seccomp W^X filter is conditional on JIT being disabled. Whether a port should default to JIT-less (with the associated performance cost) to recover that protection on stock Android is an open design question.
5. **Guarded security features.** The bulk pass guards *every* API 32–34 reference, including any that are security-relevant. Each guard degrades to a default rather than failing closed. A review of which guards touch security-relevant behaviour has not been done.
6. **Untested paths.** Twenty unguarded constructor sites and all untested Android versions remain unknown behaviour, including any security-relevant behaviour in them.
