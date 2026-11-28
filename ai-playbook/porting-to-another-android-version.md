# Porting to another Android version

This project targets Android 12 (API 31). What changes if you target something
else — and what does not.

## What does not change

* The mechanism: R8 deleted the guards; you must re-guard at the call site or
  behind a helper.
* The DEX constraint: `classes.dex` stays full; helpers go elsewhere.
* The rules: evidence before edits; never add a method reference to the first DEX;
  never weaken a security control.
* The verification: validate generated helpers, then launch, then test flows.

## What changes

### 1. The threshold set

Every helper is guarded at the true minimum API of its target method. Change the
target level and different methods become relevant:

| Target | References that matter |
|---|---|
| API 30 (Android 11) | Everything at 31/32/33/34 plus API-30 additions (`WindowInsetsController`, `getRootWindowInsets` fallbacks, notification channels API 30 behaviour) |
| API 31 (Android 12, this project) | 235 references: 3 × API 32, 82 × API 33, 150 × API 34, plus the API-30 folds |
| API 32 | Excludes the 3 API-32 references; still needs all 82/150 |
| API 33 | Needs only the 150 API-34 references |
| API 35+ | Possibly none from this set, but new API-35 calls may exist in a newer upstream build |

The thresholds come from `android.jar`, so **install the platform jars for every
level you care about** before running the generator:

```bash
sdkmanager "platforms;android-29" "platforms;android-30" "platforms;android-31" \
           "platforms;android-32" "platforms;android-33" "platforms;android-34"
```

The scan and the generator both read them; a missing jar becomes an "unresolved"
reference, which is a silent correctness bug.

### 2. The resource split

The split is driven by which `@android:color/system_*` tokens and styles exist at
which level:

* `values/` must contain definitions valid at your **minimum** API (29 for this
  project). If you go below 29, the native library will not load anyway.
* `values-v31/` holds the API-31 dynamic palette mapping.
* `values-v34/` holds dynamic-colour styles.

For a target of API 29, the baseline must be self-sufficient: static hex fallbacks
for every token the app references. Missing one produces an inflation failure at
runtime, not a build error.

### 3. The native API floor

Check the native library before promising a version:

```bash
readelf -d lib/arm64-v8a/libchrome.so | grep -i needed
strings lib/arm64-v8a/libchrome.so | grep -E "^LIBC|GLIBC" | sort -u | head
```

Chromium's Android build declares a minimum API; below it, symbols are missing and
the library will not load. This project found API 29 to be the floor. **Do not
lower `minSdkVersion` below the native floor** — it turns a clean install failure
into a crash.

### 4. The test matrix

Test at the **lowest** level you support, not the one you use daily. Failures are
ordered: only the first one is visible per run, so the lowest level gives the most
information per build.

Minimum matrix for a new target level:

| Environment | Purpose |
|---|---|
| Lowest supported API | Startup chain, rendering, menu, settings, config ruleset |
| One mid-range API | Guards at intermediate thresholds (e.g. API 33 when targeting 31) |
| Highest tested API | Regression: prove the guards did not break the modern path |
| Target hardware architecture | The only run that proves the deliverable |

### 5. Android 13 specifically (API 33)

This is the largest gap in the current project. API 33 introduced the Java 11
string methods (`String.strip()`, `isBlank()`), `LocaleManager`,
`OnBackInvokedCallback`, `ValueAnimator$DurationScaleChangeListener` and
`InputStream.readAllBytes()`. All of these are guarded at 33 in this patch set, so
on an API 33 device they are expected to take the *platform* path. That path has
never been executed. If you have an API 33 device, this is the highest-value test
available.

### 6. Android 15/16/17 (API 35+)

A newer upstream build may reference API 35+ methods. The same scan applies: run it
against `android-35/android.jar` with the target level set to your minimum. Do not
assume the existing 235-reference list is complete for a newer APK.

Also expect new GrapheneOS-specific call sites (`CustomOSApis`), which need guards
of their own when the class does not exist on stock Android.

### 7. A different app entirely

If you are applying this to something other than Vanadium (a WebView build, a
different Chromium fork), the approach still holds but three things must be
re-derived:

1. Whether the first DEX is at the ceiling (it may not be, which changes everything).
2. Which config/companion package the app trusts, and how that trust is expressed.
3. Which native library must be preserved bit-identically.

Do not copy this project's patch numbers or helper names; regenerate them from your
own scan so the record matches your binary.

## A short checklist for a new target

- [ ] Target API chosen, platform jars installed for every level in range
- [ ] Native API floor verified with `readelf` / symbol inspection
- [ ] DEX budget measured, recorded
- [ ] Method and class scans run against the target jar
- [ ] First crash reproduced and captured
- [ ] Crash chain cleared one exception per build
- [ ] Bulk pass run, helpers validated
- [ ] Resource split adjusted for the new baseline
- [ ] Lowest-API functional test passed
- [ ] Regression test on the highest supported API passed
- [ ] Deliverable architecture built and statically verified
- [ ] Hashes updated in every document that quotes them
- [ ] Limitations written down, including what was never run
