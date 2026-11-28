<!--
  One change per pull request. If the change is not tied to an observed problem,
  open an issue first — patches without evidence are not merged.
-->

## What this changes

<!-- One or two sentences. What behaviour changes, and where. -->

## Why

<!-- The evidence: exception, stack trace, scan output, or the document line that is wrong. -->

```
paste the relevant log / trace / output here
```

## Type of change

- [ ] Compatibility repair (smali / patch)
- [ ] Tooling or build script
- [ ] Documentation
- [ ] Repository metadata

## Checks performed

- [ ] `classes.dex` still at or below 65,536 `method_ids` (state the count)
- [ ] All generated helpers validated: `check_apiguard.py` prints `ApiGuard.smali: OK`
- [ ] `libchrome.so` unchanged (if the change touched anything that could affect packaging)
- [ ] Signature and `zipalign -P 16` verified (if an APK was built)
- [ ] Runtime-tested, and the result is stated below with API level and architecture

## Test environment

| Field | Value |
|---|---|
| Android version / API | |
| Architecture | |
| Device or AVD | |
| Config package installed | |
| APK SHA-256 | |

## What was *not* tested

<!-- Be explicit. Static check treated as a runtime test will be caught in review. -->

## Notes for the reviewer

<!-- Anything subtle: a branch sense that looks inverted but is not, a threshold
     taken from android.jar, a guard that fails open deliberately. -->
