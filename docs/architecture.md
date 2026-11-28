# Architecture

This document describes the structure of the artifacts this project produces, which parts were inherited from upstream and which were changed.

## 1. Two packages, two roles

Universal Vanadium is not a single APK in the upstream design, and it is not one here.

| Package | Role | Source | Changed by this project |
|---|---|---|---|
| `app.vanadium.universal` | The browser | upstream `VanadiumBrowser.apk` | manifest identity, smali guards, resources, signature |
| `app.vanadium.universal.config` | Configuration payload (adblock ruleset, baseline command-line flags) | upstream `VanadiumConfig.apk` | manifest identity, signature |

The browser runs without the configuration package. In that state it logs `not initializing parsing with unverified config package`, keeps running, and loses the adblock ruleset and the baseline flag set that the configuration package normally supplies. This is upstream behaviour, not a port defect.

The two packages are bound by a certificate pin inside the browser's DEX: the browser computes the signing certificate digest of the installed config package and compares it against a 32-byte constant. The port changes that constant and the expected package name string; it does not remove the check. Capture from the API-34 test run with a deliberately mis-signed config package:

```
W cr_VanadiumConfParser: not initializing parsing with unverified config package
```

## 2. Layers inside the browser APK

```
repaired_browser.apk
├── AndroidManifest.xml         package app.vanadium.universal, minSdk 29, targetSdk 36
├── classes.dex                 65,536 method_ids — at the uint16 ceiling
├── classes2.dex                18,245 method_ids — generated uv.repair.* helpers
├── webapk8.dex                 105 method_ids — WebAPK host
├── lib/arm64-v8a/libchrome.so  native Chromium engine, byte-identical to upstream
├── res/                        upstream resources + values-v31/ + values-v34/ overlays
└── assets/                     upstream assets (unmodified)
```

Reading these layers in dependency order:

**Native engine (`libchrome.so`).** The whole browser — Blink, V8, networking, the compositor, the sandbox renderer binary — lives here. Its Java-visible surface is a set of `JNI` entry points registered from the Java side. This file is not touched. Its SHA-256 in the delivered APK equals upstream's (`18ffa9c8…`), which is checked on every build.

**Java/DEX layer.** Chromium's Android "browser" Java code: activity lifecycle, tab model, profile management, preferences, the content-layer client, and the glue that calls into native code. This is where the compatibility problem lives, because it was compiled against a newer platform SDK than the target devices run.

**`uv.repair.*` helpers.** A small set of classes added to `classes2.dex`. They are the only genuinely new code in the APK. Each helper is a static method with the same parameter list as the platform call it replaces, plus a version test. No helper is reachable except through a rewritten call site.

**Resources.** Upstream ships a single `values/` set produced at compile SDK 37. Colour tokens such as `@android:color/system_primary_light` only resolve on API 31+, and dynamic colour styles only on API 34+. The port splits the affected tokens into a baseline `values/` set, a `values-v31/` set (80 mapped tokens) and a `values-v34/` set.

**Manifest.** `package` and the component names derived from it are changed; the permission set, `isolatedProcess` service declarations (`SandboxedProcessService0..39`), `ZygotePreload`, `minSdkVersion 29`, `targetSdkVersion 36` and the `<original-package>` marker are retained from upstream.

## 3. Process model

The process layout is stock Chromium and is unchanged by the port. Observed during the API-31 end-to-end run (six processes for a single tab):

| Process | Role |
|---|---|
| `app.vanadium.universal` | Browser process: UI, tab model, network service host |
| `:priv_sep` | Privileged service process |
| `:sandboxed_process0..N` | Renderers, one per site under strict site isolation |
| zygote | App zygote (`ZygotePreload`) |

Site isolation, origin-keyed processes and the sandbox are properties of these declarations plus the native code, not of the Java compatibility layer. The repairs do not alter any of them.

## 4. What the repairs change, structurally

Every repair is one of four shapes:

1. **Call-site redirection.** `invoke-*` to a platform method becomes `invoke-static` to a helper with the same registers. The helper contains the original call behind `if-ge sdk, threshold, :real`. Used for 399 call sites / 200 helpers.
2. **Inline constant substitution.** A call whose value is knowable at compile time on the target platform is replaced by a constant — for example `Process.isSdkSandbox()` becomes `const/4 v0, 0x0`, which also *removes* a method reference. Used where the value is semantically fixed (a normal browser install is never an SDK sandbox).
3. **Block guards.** A short `SDK_INT` test inserted around a block that constructs or casts to a class that does not exist below the threshold. Used for class loads, `check-cast` and listener registration that cannot be expressed as a call redirection.
4. **Resource splitting.** Moving tokens into version-qualified resource directories instead of editing values.

Nothing changes control flow of surrounding code, register allocation of the enclosing method, or the method's `.locals` count — except where a block guard deliberately adds one register to a method that had a spare slot, which is recorded in the corresponding patch.

## 5. Signature and identity

The APK is signed with a v3 scheme using the project's Android debug certificate, SHA-256 `8dcbb98fb6d14b576ebfb3c1d29a8c32e49b8dc30ce214fa9b6c1dc86fd388be`. Because both packages are signed with the same key, the browser's pin and the config package's signature agree.

The signature is an *artifact of the build*, not a trust anchor for users. See [`security-model.md`](security-model.md).

## 6. Build-time and run-time relationship

```mermaid
sequenceDiagram
    participant U as Upstream APK
    participant D as apktool decode
    participant P as Patch + generator
    participant B as apktool build / zipalign / apksigner
    participant R as Device

    U->>D: decode (smali, res, manifest)
    D->>P: apply patches 01–22, generate ApiGuard
    P->>B: rebuild + sign (v3)
    B->>R: install
    R->>R: Application.attachBaseContext
    Note over R: guarded calls return defaults on API < threshold
```

The important property is that patching happens on decoded sources, and the pipeline re-derives each platform method's true minimum API level from the installed `android.jar` files rather than assuming a level. That is why the same patch set produces correct guards for API 32, 33 and 34 calls rather than a single blanket threshold.
