# Regression results

Recorded runs from 2026-11-27, on the artifacts whose hashes appear in
[`../docs/provenance.md`](../docs/provenance.md).

* Browser: `repaired_browser-x86_64.apk`, 380,235,145 bytes, SHA-256 `6988fe7196167c84571364ab9be21de572d513a1c5fe1d8c8846c744f7271f62`
* Config: `repaired_config.apk`, 11,524,039 bytes, SHA-256 `46a10e4e6247b4b7740f37728d08009b9390f111c0452a3a4d6d649ac8c72b49`

> Note: an earlier version of this table quoted `698c55c0…` for the x86_64 APK.
> That hash belongs to a build made before the final rebuild; the value above was
> measured while preparing this repository.

## A. Android 12 (API 31) — `uv_api31`, x86_64

| Check | Observation | Result |
|---|---|---|
| Cold launch | `TotalTime: 2264 ms`, `Displayed` recorded | Pass |
| Process survival | pid alive at t+10 s through t+40 s; six processes (browser, zygote, privileged service, three sandboxed renderers) | Pass |
| Native library | `cr_LibraryLoader: Successfully loaded native library` | Pass |
| Local HTTP + JavaScript | Page rendered; `JS executed OK` written inside a sandboxed renderer | Pass |
| HTTPS | `https://example.com` loaded and rendered | Pass |
| App menu | Three-dot menu opened | Pass |
| Settings | Vanadium settings screen rendered (Material 3) | Pass |
| Back navigation | Returned cleanly; crash buffer empty | Pass |
| Config 227 ruleset | `…/Subresource Filter/Indexed Rules/38/227/Ruleset Data` = 9,091,424 bytes | Pass |
| Crashes during run | None | Pass |

## B. Android 14 (API 34) — `arena_test`, x86_64

| Case | Setup | Observation | Result |
|---|---|---|---|
| A | Browser alone | `ChromeTabbedActivity` launched, no crash, logged `not initializing parsing with unverified config package` | Pass |
| B | Browser + config 227 | Installed, launched, zero unverified warnings, zero crashes | Pass |
| C | Browser + config 227 signed by a wrong key | Config refused: `W cr_VanadiumConfParser: not initializing parsing with unverified config package`; browser kept running, zero crashes | Pass — pin enforced |
| D | Config 228 over 227 | Installed and applied (`Previous version is not from config apk, treating as outdated`), zero crashes | Pass |
| D′ | In-place downgrade 227 over 228 (`adb install -r -d`) | Timed out at 300 s (API 34 restricts non-debuggable downgrades); resolved by clean uninstall + install | **Timeout — platform restriction, not a product failure** |
| Clean verify | Fresh non-incremental install, cold launch | Cold start 3.9 s, four processes, ruleset 9,091,424 bytes, page rendered, no `VerifyError` / `NoSuchMethodError` / crash | Pass |

## C. Static verification of the delivered ARM64 APK

| Check | Observation | Result |
|---|---|---|
| Size and hash | 347,647,479 bytes, `1ff7e61c…7781` (re-verified while preparing this repository) | Pass |
| `classes.dex` method_ids | 65,536 | Pass |
| `classes2.dex` method_ids | 18,245 | Pass |
| `webapk8.dex` method_ids | 105 | Pass |
| Signature | v3, `C=US, O=Android, CN=Android Debug`, SHA-256 `8dcbb98f…88be` | Pass |
| Alignment | `zipalign -P 16` clean | Pass |
| Native library | `lib/arm64-v8a/libchrome.so` SHA-256 `18ffa9c855ae867b13e1741cc928447a4b47c915d1c2762a09630431740089c6`, byte-identical to upstream (re-verified by extraction and `cmp` while preparing this repository) | Pass |
| Generated helpers | 200 helpers, `if-lt` on every fallback branch, zero inverted | Pass |
| Launch on ARM64 hardware | Never attempted | **Not tested** |

## D. What these results do and do not prove

They prove the DEX, resources and framework interaction work on Android 12 and 14
for the tested flows, on x86_64.

They do not prove:

* ARM64 execution, including native code generation and ARM64-specific library loading.
* Android 10, 11 or 13 behaviour.
* Anything about the untested browser features listed in `test-matrix.md`.
* That the guards' fallback semantics are right for every one of the 399 call sites —
  only that they are structurally valid and that the tested flows do not crash.

## E. Excluded observation

The ARM64 APK installs on the API-34 AVD (which advertises ARM64 through `libndk`
translation) and dies with `SIGSEGV_ACCERR` at `libchrome.so+0x65d95ac`
(`paciasp`), identically across every attempt. That is a translation artefact and
is excluded from the results as evidence about ARM64 hardware.
