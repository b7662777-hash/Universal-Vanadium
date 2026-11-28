# Support

There is no commercial support and no support contract. This document exists to send each question to the right place, because most problems with this project are not this project's problems.

## First, identify what kind of problem you have

| Symptom | Where it belongs | Why |
|---|---|---|
| The APK will not install, or installs and closes immediately | **This project** — bug report | Installation and startup are exactly what the port changes |
| The browser works, but a page renders wrongly, or a site misbehaves | **Upstream** (Chromium / Vanadium) unless it reproduces only on Android 12–13 | Rendering is the engine's behaviour, and the engine is unmodified |
| A specific site breaks only on the ported build and not on official Vanadium on the same device | **This project** — bug report | That is a compatibility effect, and it is interesting |
| Adblock does not work | **This project** — check the config package first | Documented in [`docs/troubleshooting.md`](docs/troubleshooting.md) |
| "This does not feel as hardened as GrapheneOS" | **Documentation** — [`docs/security-model.md`](docs/security-model.md) | It is a known, structural limitation, not a bug |
| A Chromium security advisory applies to version 158 | **Upstream** | This project has no update channel; see [`docs/known-limitations.md`](docs/known-limitations.md) §8 |
| Building the APK fails | **This project** — bug report with the full build log | Include the log; the pipeline is published |
| Signing or key management | **This project** — see [`docs/signing-and-package-identity.md`](docs/signing-and-package-identity.md) | Known limitation: debug key |
| A vulnerability | **Private report** — [`SECURITY.md`](SECURITY.md) | Never a public issue |

## What to include in a support request

The issue template asks for this; the short version:

```
Android version and API level:
Device model:
CPU architecture (arm64-v8a / other):
APK SHA-256:
Config package installed: yes/no
Steps to reproduce:
Expected:
Actual:
Logcat excerpt (first E AndroidRuntime block, personal data removed):
```

A report with those fields can usually be triaged in one pass. A report without them usually cannot be triaged at all.

## What you should not expect

- A response time. This is a single-maintainer project.
- A fix for anything inherited from upstream Chromium. The engine is not rebuilt here, so upstream bugs stay until upstream fixes them.
- Support for Android 9 or below. The native library requires API 29.
- Support for versions the documentation lists as untested, beyond collecting your report.

## Before opening an issue

Check [`docs/troubleshooting.md`](docs/troubleshooting.md) and the compatibility table in [`README.md`](README.md). Several common failures have exact known causes, and the logcat line tells you which one you have.
