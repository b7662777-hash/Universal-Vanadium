# Testing

There is no automated test suite for the Android behaviour of this project — the
tests are device runs, captured as logs. This directory records what was tested,
what the results were, and what a reviewer can repeat.

| File | Contents |
|---|---|
| [`test-matrix.md`](test-matrix.md) | Every environment, case and check that was planned or executed |
| [`regression-results.md`](regression-results.md) | Recorded results from the API 31 and API 34 runs |
| [`validation-checklist.md`](validation-checklist.md) | Manual checklist for validating a build you did not produce |

## The three kinds of check

**1. Static checks** — run on the APK, no device needed:

```bash
apkanalyzer dex packages --files classes.dex classes2.dex   # method_ids budget
python3 scripts/analysis/check_apiguard.py <tree>/smali_classes2/uv/repair/ApiGuard.smali
apksigner verify --print-certs repaired_browser.apk
zipalign -c -P 16 -v 4 repaired_browser.apk
unzip -p repaired_browser.apk lib/arm64-v8a/libchrome.so | sha256sum
```

These catch the failure modes this project has actually hit (register-width
errors, DEX overflow, wrong signer, misaligned packaging, substituted native
library). They do not catch a wrong compatibility decision.

**2. Emulator runs** — API 31 and API 34, `x86_64`. They exercise the DEX,
resources and framework interaction, which is where the compatibility work is.

**3. Hardware runs** — none yet. This is the project's largest gap.

A static check is not a runtime test, and an emulator run is not a hardware run.
Reports that blur the distinction are not useful here.
