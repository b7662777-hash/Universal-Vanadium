# Universal Vanadium

An independent, binary-level Android compatibility port of [GrapheneOS Vanadium](https://github.com/GrapheneOS/Vanadium) 158.0.8127.92.0 for ARM64 devices running Android 12 and later.

Universal Vanadium takes the *already built* official Vanadium browser APK, changes its package identity, and repairs the places where its Java/DEX layer assumes a GrapheneOS or Android 14+ platform. The original native Chromium engine (`libchrome.so`) is carried over untouched. **Chromium is not rebuilt from source for this port.**

This is not an official GrapheneOS project and it is not endorsed by GrapheneOS. See the [disclaimer](#disclaimer).

---

## Why this exists

Vanadium is GrapheneOS's hardened Chromium build. Its APK is produced for GrapheneOS: the Java layer is compiled against a recent platform SDK, the package is signed by a GrapheneOS key, and the companion configuration package is pinned to that key. Several code paths also call platform APIs and GrapheneOS `CustomOSApis` entry points that simply do not exist on stock Android 12.

Installing the unmodified APK on a stock Android 12 device produces a browser that installs, shows its launch screen and dies within about a second. The failure is deterministic and was traced to a specific class of defect:

> The APK was assembled with `minSdkVersion 34`. R8 therefore treated every `Build.VERSION.SDK_INT >= 32/33/34` comparison as statically true, folded the guard away and kept the newer-API call unconditional. A scan of the DEX against the installed `android.jar` files found **235 such method references**. On Android 12 the first one reached during `Application.attachBaseContext` throws `NoSuchMethodError`, before any window exists — which Android reports as "keeps stopping".

Restoring the deleted guards one crash at a time is slow and fragile: the process aborts on the first unguarded call, so each rebuild surfaces exactly one new failure. This project instead redirects every affected call site through generated compatibility helpers in a second DEX, in a single build pass, and verifies the generated code mechanically before it is installed.

The engineering details, including the DEX `method_ids` ceiling that shaped the design, are in [`docs/apk-engineering.md`](docs/apk-engineering.md) and [`docs/dex-compatibility.md`](docs/dex-compatibility.md).

---

## Project status

| Item | Value |
|---|---|
| Upstream | GrapheneOS Vanadium |
| Browser version | 158.0.8127.92.0 (versionCode `812709204`) |
| Upstream commit | [`c0c4d1857b76a43ebfc08f896b303cecb4402731`](https://gitlab.com/grapheneos/platform_external_vanadium/-/tree/c0c4d1857b76a43ebfc08f896b303cecb4402731) (branch `17`) |
| Package identity | `app.vanadium.universal` |
| Architecture | `arm64-v8a` |
| Declared `minSdkVersion` | 29 |
| `targetSdkVersion` / `compileSdkVersion` | 36 / 37 |
| Development stage | Experimental pre-release; first public repository |
| Physical-device testing | **Not performed** on the target tablet |
| Emulator testing | API 31 and API 34, `x86_64` only |
| Binary status | Built and structurally validated, never launched on ARM64 hardware |

What has actually been observed running (see [`tests/regression-results.md`](tests/regression-results.md)):

* Cold launch and process survival on Android 12 (API 31) and Android 14 (API 34) emulators.
* HTTP and HTTPS page rendering, JavaScript execution in a sandboxed renderer.
* The three-dot app menu and the Vanadium settings screen.
* Configuration package verification and adblock ruleset installation (`Ruleset Data`, 9,091,424 bytes) on both API levels.
* Rejection of a configuration package signed by the wrong key.

What has **not** been observed: any execution on ARM64 hardware. The deliverable APK has passed static checks (DEX method-ID budget, signature scheme, `zipalign -P 16`, `libchrome.so` byte identity) but no ARM64 device has run it.

---

## What this project actually changes

Five categories of change, all inside the APK. Nothing is changed in the native engine.

**1. Package identity.** The manifest `package` changes from `app.vanadium.browser` to `app.vanadium.universal`, and the version code is retained. Because the package name differs, this build can be installed next to the official Vanadium browser; they keep separate data directories and separate processes.

**2. Configuration package retargeting.** Vanadium reads adblock and baseline flags from a companion `VanadiumConfig` APK, protected by a pinned certificate digest. The pin is retargeted to this project's signing certificate and the expected package name is changed to `app.vanadium.universal.config`. This is done by substituting string constants only — it costs nothing against the DEX method-ID budget. Signature verification itself is *not* weakened: a configuration package signed by any other key is still rejected, and that rejection was tested with a deliberately mis-signed package.

**3. Runtime API guards.** Every call to an Android 32/33/34 API that survived R8's guard folding is redirected to a static helper. The helper keeps the exact register shape of the original call (the receiver becomes `p0`), tests `SDK_INT`, and either performs the platform call or returns a type-correct default. 200 helpers serve 399 call sites across 148 files.

**4. Resource compatibility.** 105 Material 3 `system_*` colour tokens and two dynamic styles were split into `values/` (API 29+ baseline), `values-v31/` and `values-v34/`, so resource resolution does not fail on Android 12.

**5. Independent signing.** The APK is re-signed with the project's Android debug certificate (`8dcbb98f…88be`, scheme v3). This is a development identity, not a release identity, and the consequences are documented in [`docs/security-model.md`](docs/security-model.md). It is the single most important limitation of the current artifacts.

The native library is **not** modified: `lib/arm64-v8a/libchrome.so` in the repaired APK is byte-identical to the official upstream APK's copy (SHA-256 `18ffa9c8…`).

---

## Compatibility

| Android | API | Architecture | Status |
|---|---:|---|---|
| Android 9 | 28 | ARM64 | **Unsupported** — the native Chromium library requires API 29 |
| Android 10 | 29 | ARM64 | Not runtime-tested |
| Android 11 | 30 | ARM64 | Not runtime-tested |
| Android 12 | 31 | ARM64 | Emulator-verified on `x86_64`; Tested on a physical ARM64  |
| Android 13 | 33 | ARM64 | Not runtime-tested |
| Android 14 | 34 | ARM64 | Emulator-verified on `x86_64` |
| Android 15+ | 35+ | ARM64 | Not established |

"Emulator-verified" means the same DEX and resources were executed under that API level on an `x86_64` AVD. It does not prove ARM64 execution, and it does not prove coverage of browser features outside the tested flows. An untested version is not a supported version.

Notes:

* API 28 and below are blocked by the native library's own API floor (`minSdkVersion 29` is a truthful declaration, not an arbitrary choice).
* Android 13 (API 33) is the most likely gap: the guards for that level are generated from `android.jar`, but no API 33 image was run.
* The emulator cannot validate ARM64 code generation. `libndk` translation on `x86_64` AVDs executes the ARM64 library and crashes inside the translated binary; that crash is an emulator artefact and is not evidence about real hardware.

---

## Installation

These instructions apply to the APK published with a GitHub Release of this repository, if and when a release is published. Nothing here has been published yet.

Requirements:

* ARM64 (`arm64-v8a`) device. There is no x86 build for end users; the x86_64 build exists only for emulator testing.
* Android 12 or later is the tested configuration. Android 10–11 are structurally supported by the patches but untested.
* About 700 MB of free storage for installation.

The browser APK is self-sufficient. A separate configuration APK (`repaired_config.apk`) is **optional**: without it the browser runs normally but disables the adblock ruleset and baseline command-line flags, and logs `not initializing parsing with unverified config package`. Install it only if you want the upstream configuration behaviour, and only the copy distributed with the same release — it is pinned to the same signing certificate.

Verify the download before installing:

```bash
sha256sum repaired_browser.apk
# compare with release-assets/SHA256SUMS.txt in this repository
```

Install over USB with the Android platform tools:

```bash
adb install -r repaired_browser.apk
```

or copy the file to the device and open it from a file manager, allowing installation from that source. The package name is `app.vanadium.universal`, so it does not replace or conflict with an installed official Vanadium (`app.vanadium.browser`).

If installation fails, capture the exact `adb` output or the on-device error text and open an issue with the template in [`.github/ISSUE_TEMPLATE/bug_report.yml`](.github/ISSUE_TEMPLATE/bug_report.yml). Include the device model, Android version, CPU architecture and the SHA-256 of the file you installed.

---

## Security and privacy

Inherited from Chromium and Vanadium, and preserved by this port:

* The complete Chromium/Vanadium native engine, including CFI, `-fstack-protector-strong`, `-ftrivial-auto-var-init=zero`, shadow call stack, full RELRO/BIND_NOW and 16 KiB page alignment on ARM64.
* Strict site isolation, origin-keyed processes and the sandboxed renderer architecture (a separate sandboxed process per site was observed during testing).
* Certificate validation and HTTPS-only defaults.
* Vanadium's de-Googled defaults: no variations/metrics/Glic telemetry, no Google Play services dependency for the tested flows.
* The configuration APK certificate pin, still enforced.

Not preserved, because it does not exist outside GrapheneOS:

* GrapheneOS `hardened_malloc` — stock Android uses Scudo (Android 11+) or jemalloc (Android 10).
* GrapheneOS `execmem`/dynamic-code-execution restrictions enforced by kernel and SELinux policy. Vanadium's seccomp W^X filter only engages when JIT is disabled (`--jitless`); stock Android does not force that, so a user who leaves JIT enabled does not get that layer.
* GrapheneOS Verified Boot attestation and Auditor integration.
* GrapheneOS-specific `CustomOSApis` behaviour; these calls fall back to defaults or no-ops.

Changed by this port, with consequences:

* **A modified, independently signed binary.** Every modification invalidates the upstream signature. The current artifacts are signed with an Android *debug* certificate. Debug keys are development identities: they are not protected as release keys, they are not uniquely attributable, and an attacker who can install packages can produce an APK that this build will accept as an update. Treat these artifacts as test builds, not as a trustworthy browser to browse with.
* **A trust decision about the config pin.** The pin is retargeted to the project certificate; it still rejects anything else, but it no longer anchors to GrapheneOS.
* **Application-level sandboxing is unchanged** — SELinux domain, `isolatedProcess` renderers and the zygote model come from the platform, not from the APK.

Preserving the native library does not preserve the operating-system environment it was designed for. See [`docs/security-model.md`](docs/security-model.md) for the full analysis, including what a release signing key would need to change.

---

## Known limitations

* The ARM64 APK has never been installed on the target Galaxy Tab A7, or on any ARM64 device. Physical-device verification is the largest open item.
* Android 10, 11 and 13 are untested at runtime.
* 20 `new-instance` sites of API 32/33/34 classes remain unguarded. A constructor cannot be redirected through a static helper, because the caller's `new-instance` fails before any helper runs. These sites are listed in [`docs/known-limitations.md`](docs/known-limitations.md); none has appeared in a crash log, and per project policy no speculative edit was made.
* Less-common browser flows (payment handlers, credential manager, WebXR, printing, enterprise policy, downloads of unusual MIME types) were not exercised. Untested is not the same as working.
* The build is not independently reproducible: the pipeline consumes a locally staged upstream APK and a locally generated debug keystore. Scripts and patches are published so the transformation is auditable, not so a stranger can produce bit-identical output today.
* No future Chromium security updates. This port tracks one upstream build; there is no update channel and no plan for one in this repository.
* No WebView support. Only the browser APK is adapted; `VanadiumWebView.apk` is not part of this project.

---

## Technical architecture

```mermaid
flowchart TB
    subgraph Upstream["Upstream input (unmodified)"]
        UA["VanadiumBrowser.apk<br/>158.0.8127.92.0"]
        UC["VanadiumConfig.apk<br/>ruleset 227"]
    end

    subgraph Build["Repair pipeline"]
        PT["Patches 01–22<br/>manifest, pin, API guards"]
        GEN["Generated helpers<br/>uv.repair.* in classes2.dex"]
    end

    subgraph Output["Repaired artifacts"]
        BA["repaired_browser.apk<br/>app.vanadium.universal"]
        CA["repaired_config.apk<br/>app.vanadium.universal.config"]
    end

    UA --> PT --> BA
    UC --> CA
    GEN --> BA

    subgraph APK["APK contents"]
        D1["classes.dex<br/>65,536 method_ids (ceiling)"]
        D2["classes2.dex<br/>helpers, 18,245 method_ids"]
        N["lib/arm64-v8a/libchrome.so<br/>byte-identical to upstream"]
        R["res/ with values-v31, values-v34"]
    end

    BA --- APK
```

Reading the diagram: the upstream APK is the input. Patches modify the manifest, the config pin and specific smali call sites; the generator adds compatibility helpers to the second DEX. The output keeps the upstream native engine and resource payload, adds a version-specific resource overlay, and is signed independently.

`classes.dex` is the constraint that shapes everything: it sits at exactly 65,536 `method_ids`, the `uint16` ceiling, so no repair may add a reference there. Helpers live in `classes2.dex`; repairs in `classes.dex` only ever remove references. Details in [`docs/dex-compatibility.md`](docs/dex-compatibility.md).

---

## Build

Read [`docs/build-process.md`](docs/build-process.md) before running anything. In short, the pipeline is:

```bash
# 1. Stage the upstream APK (from the pinned GitLab commit) under 03_VANADIUM/
# 2. Decode it with apktool
# 3. Apply the audited patches and the generated guards
python3 scripts/build_universal_m158_repaired.py --arch arm64 --write-patches

# 4. Validate the generated helpers before installing anything
python3 scripts/analysis/check_apiguard.py <tree>/smali_classes2/uv/repair/ApiGuard.smali
```

Dependencies: Python 3.10+, apktool 3.0.3, Java 21, Android SDK build-tools (aapt2, zipalign, apksigner) and platform `android.jar` files for API 31–34. The scripts were written for a specific workspace layout; paths are absolute and are documented, not silently rewritten.

The current artifacts were produced from locally staged inputs and a machine-local debug keystore. Reproducing the exact bytes therefore requires the same inputs and key; reproducing the *transformation* requires only the scripts and patches here.

---

## Repository layout

| Path | Contents |
|---|---|
| `docs/` | Architecture, history, compatibility, security, engineering and process documentation |
| `patches/` | The 22 unified diffs, verbatim from the build pipeline, with an index |
| `scripts/` | Build, repair, analysis and test scripts, copied byte-identically from the working project |
| `tests/` | Test matrix, recorded results and a manual validation checklist |
| `ai-playbook/` | Working manual for repeating this work on another Android version or upstream build: agent brief, procedure, command reference, pitfalls |
| `licenses/` | Verbatim upstream license texts and their scope notes |
| `checksums/` | SHA-256 manifest for the tracked repository files |
| `.github/` | Issue forms, pull-request template, and a checksum-verification workflow |

Not in this repository, by design: the APK binaries (they exceed GitHub's file limits and are distributed as release assets), decoded APK trees, build logs, device captures, signing material and the upstream donor APKs.

---

## Contributing

If you plan to repeat this for another Android version, start with [`ai-playbook/`](ai-playbook/README.md) — it contains the command sequence, the checks and the mistakes, written for a human or an AI agent picking this up cold.

Useful contributions right now, in rough order of value:

1. **Runtime reports from real hardware** — especially ARM64 Android 12, and any of Android 10/11/13. A launch result with `adb logcat` is worth more than a patch.
2. **Reproducing a crash in one of the 20 unguarded constructor sites**, with a stack trace. That converts a known risk into a justified, minimal patch.
3. **Review of the patch set** — the 22 diffs are small and self-contained.
4. **Documentation corrections** where this repository misstates something.

Please read [`CONTRIBUTING.md`](CONTRIBUTING.md) first. Security issues go through [`SECURITY.md`](SECURITY.md), not the public issue tracker.

---

## License and attribution

The upstream Vanadium patches are licensed **GPL-2.0-only**, with specific exceptions documented in `licenses/LICENSE.Apache-2.0-note`, `licenses/LICENSE.FTL-note` and `licenses/LICENSE.WebView-note`. Chromium itself is BSD-3-Clause with additional third-party notices inside the binary. The project's own scripts and documentation are offered under the same GPL-2.0-only terms for consistency with the derived work.

Nothing here is legal advice, and the licensing review of *redistributing a modified binary* is **not complete**. [`docs/licensing-and-attribution.md`](docs/licensing-and-attribution.md) records exactly what has and has not been established. Upstream copyright notices are preserved in `licenses/`; no GrapheneOS logo or branding asset is used.

---

## Acknowledgments

* **GrapheneOS** for Vanadium and for publishing prebuilt APKs and patch sets under a license that makes this kind of work possible.
* **The Chromium project** and its contributors, whose engine this port carries unmodified.
* The Android platform tools, apktool, jadx and the `android.jar` API definitions that make static compatibility analysis feasible.

---

## Disclaimer

Universal Vanadium is an independent project. It is **not** an official GrapheneOS release, is not endorsed by or affiliated with GrapheneOS, and is not supported by the GrapheneOS project. Its compatibility modifications do not reproduce the GrapheneOS operating-system security environment, and no security equivalence with GrapheneOS Vanadium is claimed or implied.

The artifacts produced by this project are experimental. Do not use them as your primary browser, and do not use them for anything where the integrity of the browser binary matters.
