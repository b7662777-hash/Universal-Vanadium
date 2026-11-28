# AI playbook

This folder exists so that the next person — or the next AI agent — can repeat this
work for a different Android version, a different upstream build, or a different
device, without rediscovering everything the hard way.

It is not documentation of *this* port. That is in [`../docs/`](../docs/). This is
the working manual: the order of operations, the exact commands, the checks that
must pass before anything is installed, and the mistakes that cost the most time.

| File | Use it for |
|---|---|
| [`agent-brief.md`](agent-brief.md) | A complete brief to hand to an AI agent at the start of a session, including the hard rules and the current state |
| [`procedure.md`](procedure.md) | End-to-end procedure: from a fresh upstream APK to a verified artifact, step by step with expected output |
| [`porting-to-another-android-version.md`](porting-to-another-android-version.md) | What changes when the target is Android 10, 11, 13, 15… instead of 12 |
| [`command-reference.md`](command-reference.md) | Every command actually used, with argument meanings and what "good" looks like |
| [`pitfalls.md`](pitfalls.md) | The failure modes that wasted the most time, and the rule that prevents each one |

## The 60-second version

1. The upstream APK was built with a high `minSdkVersion`, so R8 deleted every
   `SDK_INT` guard and left unconditional calls to newer-API methods.
2. `classes.dex` is at exactly 65,536 `method_ids`, so you cannot add a method
   reference there. New helpers go in `classes2.dex`; `classes.dex` may only lose
   references.
3. Rewrite each affected call site to a generated helper with the same register
   list. Branch with `if-ge sdk, threshold, :real` for the platform call and
   `if-lt` for the fallback.
4. Derive every threshold from `android.jar`, never guess.
5. Validate the generated class before installing (`check_apiguard.py`), and prove
   each fix with a captured crash.
6. Test on the lowest target API first. Fix one crash at a time until the process
   survives; then run the bulk pass so the rest are handled in one build.

## What not to attempt

* Rebuilding Chromium. It is a multi-hour, 100+ GB operation and it changes the
  whole nature of the project.
* Adding methods to a full DEX "temporarily". It does not assemble.
* Blanket-guarding everything at the highest API. It silently disables features
  that work on the target.
* Guarding a `new-instance` with a call-site helper. The class load fails before
  any call; it needs a block guard.
* Trusting a build because it installed. Installation proves signing, not
  compatibility.

## If you are porting to a different Android version

Read [`porting-to-another-android-version.md`](porting-to-another-android-version.md)
first. The mechanics do not change; the threshold set, the resource qualifiers and
the test matrix do.
