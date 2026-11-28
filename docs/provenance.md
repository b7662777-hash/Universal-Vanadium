# Provenance

What the artifacts are derived from, and how to check that yourself.

## 1. Upstream source

| Field | Value |
|---|---|
| Project | GrapheneOS Vanadium |
| Repository | `https://gitlab.com/grapheneos/platform_external_vanadium` (mirrored at `https://github.com/GrapheneOS/Vanadium`) |
| Branch | `17` |
| Commit | `c0c4d1857b76a43ebfc08f896b303cecb4402731` |
| Browser version | `158.0.8127.92.0`, versionCode `812709204` |
| Chromium base | 158 (M158) |

The commit hash is recorded in the project's own download metadata (`pinned_commit_downloads.json`), which also records the URL each upstream file was fetched from. Note that summaries written elsewhere quote `c0c4d185b76a43…` — that string is missing a character; the full 40-character hash is the one above.

## 2. Upstream artifacts

Hashes as recorded when the files were staged, and re-checked during repository preparation:

| File | Bytes | SHA-256 |
|---|---:|---|
| `VanadiumBrowser.apk` (arm64) | 343,655,373 | `702ab8bf065c3790df2a632523ce4af673f18ab633eadbda9bd4915bc367d2a9` |
| `VanadiumBrowser.apk.idsig` | 2,718,088 | `dc39d2c2641219f7eaa7ed87592ae550abcef5253bdafcaca6cfe3cee57a423d` |
| `VanadiumConfig.apk` | 11,532,439 | `859af201df06d0fa2e698496f1a14b959be173f14da81cf15036df7f6d8df42a` |
| `VanadiumWebView.apk` | 189,406,104 | `67552e4ed14f01fad5bccaf193e0d0d5f384ef94fb8fafa308b3cbfa690583b7` |

These files are not redistributed in this repository. They are publicly downloadable from the upstream repository at the pinned commit, and the hashes above let you confirm your copy matches the one this project used.

## 3. Built artifacts

Measured during repository preparation on 2026-11-28, from the files in the source workspace:

| File | Bytes | SHA-256 |
|---|---:|---|
| `repaired_browser.apk` (arm64) | 347,647,479 | `1ff7e61ca93551bb4b1c6853d12974234716cba1dd2189a2412c8ed85d4f7781` |
| `repaired_config.apk` | 11,524,039 | `46a10e4e6247b4b7740f37728d08009b9390f111c0452a3a4d6d649ac8c72b49` |
| `repaired_browser-x86_64.apk` (emulator only) | 380,235,145 | `6988fe7196167c84571364ab9be21de572d513a1c5fe1d8c8846c744f7271f62` |

Properties of `repaired_browser.apk`:

| Property | Value |
|---|---|
| Package | `app.vanadium.universal` |
| Version | `158.0.8127.92.0` / `812709204` |
| `minSdkVersion` | 29 |
| `targetSdkVersion` | 36 |
| Signer | `C=US, O=Android, CN=Android Debug`, SHA-256 `8dcbb98fb6d14b576ebfb3c1d29a8c32e49b8dc30ce214fa9b6c1dc86fd388be` |
| Signature scheme | v3 |
| `lib/arm64-v8a/libchrome.so` | byte-identical to upstream, SHA-256 `18ffa9c8…` |
| `classes.dex` method_ids | 65,536 |
| `classes2.dex` method_ids | 18,245 |
| Built | 2026-11-27 22:23 |

`repaired_config.apk` is a byte copy of the verified config 227 build: package `app.vanadium.universal.config`, versionCode 227, signed with the same certificate.

### Known stale values in the project's own reports

Two documents in the source workspace quote hashes for files that were rebuilt afterwards. The values above supersede them:

| Document | Stale value | Why |
|---|---|---|
| `project_status.md` | arm64 `c624b512…` | pre-dates the last patch (R17) |
| `regression_test_results.md` | x86_64 `698c55c0…` | pre-dates the rebuild that followed |

The ARM64 hash recorded in the task brief (`1ff7e61c…7781`) matches the file on disk exactly, and was re-verified by hashing the file during preparation.

## 4. What the repair does not touch

* `lib/arm64-v8a/libchrome.so` — byte-identical to upstream.
* The permission set, service declarations, `isolatedProcess` attributes and `ZygotePreload` in the manifest.
* Any native library, asset or DEX other than `classes2.dex` (gains helpers) and `classes.dex` (loses references only).
* The configuration payload itself: `repaired_config.apk` contains the upstream ruleset, re-signed and re-named.

## 5. How to verify an artifact

```bash
# 1. Hash the file you have
sha256sum repaired_browser.apk

# 2. Check package identity, version and API levels
aapt2 dump badging repaired_browser.apk | head -4

# 3. Check the signer
apksigner verify --print-certs repaired_browser.apk

# 4. Check that the native engine is upstream's
unzip -p repaired_browser.apk lib/arm64-v8a/libchrome.so | sha256sum
# compare with: unzip -p VanadiumBrowser.apk lib/arm64-v8a/libchrome.so | sha256sum
```

Step 4 is the strongest single check available without source: it proves the engine inside this APK is the engine GrapheneOS shipped, independent of anything this project claims.

## 6. Chain of custody, honestly stated

The hashes above were computed by this project on the files it produced. They prove the files are unchanged since hashing; they do not prove who built them, and there is no external attestation. The patches and scripts in this repository are the means by which a third party can check that the binary matches its claimed construction, and no such independent check has yet been performed.
