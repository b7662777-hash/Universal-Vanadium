# Contributing

This project is a binary compatibility port of a browser. That shapes what is
useful here: a reproducible runtime observation is worth more than a large patch,
and a patch without a crash trace is unlikely to be accepted.

## Before you start

Read, in this order:

1. [`README.md`](README.md) — status, compatibility, limitations.
2. [`docs/apk-engineering.md`](docs/apk-engineering.md) — how repairs work and why.
3. [`docs/dex-compatibility.md`](docs/dex-compatibility.md) — the constraint that
   limits every option.
4. [`docs/known-limitations.md`](docs/known-limitations.md) — including the list of
   sites that are known to be unguarded.

If your change is not one of the things below, open an issue first. The cost of a
rejected large patch is high on both sides.

## Most useful contributions, in order

1. **Runtime reports from hardware.** Especially ARM64 Android 12. A launch result
   with `adb logcat` closes the project's largest open question.
2. **A crash trace from one of the 20 unguarded constructor sites.** That converts
   a documented risk into a justified, minimal guard.
3. **Evidence from Android 10, 11 or 13.** The patches target those levels; nothing
   has run them.
4. **Patch review.** The 22 diffs are small. If one is wrong, say which and why.
5. **Documentation corrections.** If this repository claims something the artifacts
   do not support, that is a bug worth fixing.

## Reporting a reproducible problem

Open a bug report with the form in `.github/ISSUE_TEMPLATE/bug_report.yml`. A
report that can be acted on contains:

- Android version and API level (`adb shell getprop ro.build.version.sdk`).
- Device model and CPU architecture (`adb shell getprop ro.product.cpu.abi`).
- Browser version and the SHA-256 of the APK you installed.
- Whether the config package was installed.
- Exact steps, expected result, actual result.
- `adb logcat -d` output from around the failure, with personal data removed.

"Does not work" cannot be investigated. A logcat excerpt with the first
`E AndroidRuntime` block can usually be diagnosed from the top frame alone.

## Submitting a patch

- One change per pull request, tied to one observed problem.
- For a code change, include the evidence: the exception, the stack trace, or the
  scan output that justifies it. Patches without evidence are not merged, even if
  they look harmless — this project's whole method is that unproven edits are how
  compatibility work goes wrong.
- Do not modify files in `patches/` in place. Patches are the historical record of
  what produced the released binaries. Add a new numbered patch instead.
- If you change the generated helpers, run the validator and include its output:

  ```bash
  python3 scripts/analysis/check_apiguard.py <tree>/smali_classes2/uv/repair/ApiGuard.smali
  # must print: ApiGuard.smali: OK
  ```

- Never add a method reference to `classes.dex`. It is at 65,536 `method_ids`. If
  your change needs a new method, it goes in `classes2.dex` and the call site is
  rewritten to reach it.
- Do not weaken certificate validation, signature verification, site isolation,
  the sandbox, or any manifest security attribute. Such a change will be rejected
  regardless of what it fixes.

## Testing expectations

State exactly what you ran and on what. Distinguish:

- **Static checks:** DEX budget, helper validation, signature, alignment, native
  library identity.
- **Emulator results:** which AVD, which API level, which architecture.
- **Hardware results:** device, Android version, architecture.

Do not describe a static check as a runtime test, and do not describe an emulator
result as a device result. The project's credibility depends on this distinction;
the existing documentation keeps it everywhere.

## Style

- **Documentation:** plain technical prose, no marketing language, no claims
  without an artifact behind them. Tables where a table is clearer than
  paragraphs.
- **Scripts:** Python 3, standard library only where possible, no network calls,
  no destructive defaults. If a script modifies files, say so at the top of the
  file and in `scripts/README.md`.
- **Smali:** match the surrounding style, keep `.line` directives where they were,
  and comment each guard with the exception it prevents.

## Security issues

Do not open a public issue for an exploitable problem. Follow
[`SECURITY.md`](SECURITY.md).

## Licensing of contributions

By contributing you agree that your contribution is offered under the terms in
[`docs/licensing-and-attribution.md`](docs/licensing-and-attribution.md) —
GPL-2.0-only, consistent with the derived work. Do not contribute code you do not
have the right to license that way.
