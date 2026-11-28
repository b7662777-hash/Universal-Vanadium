# Security policy

## Reporting a vulnerability

**Do not open a public issue for an exploitable vulnerability.**

Use GitHub's private vulnerability reporting for this repository: the **Security**
tab → **Report a vulnerability**. If that channel is not enabled when you need it,
open a normal issue that says only *"I have a security report and need a private
channel"* — with no technical detail — and a maintainer will arrange one.

There is no dedicated security email address for this project, and none is
invented here.

## What to include

- Affected artifact and its SHA-256.
- Android version, device model and CPU architecture.
- Whether the configuration package was installed.
- Reproduction steps or a proof of concept.
- Impact: what an attacker gains, and from what starting position.
- Whether the issue is specific to this port or also affects upstream Chromium or
  Vanadium.

If the issue reproduces with official Vanadium on GrapheneOS, it belongs upstream
first. Please report it to the GrapheneOS project through its own channels and tell
us the reference; we will not duplicate upstream triage.

## Scope

In scope:

- Anything in the repair pipeline, patches or generated helpers that weakens a
  security boundary — sandboxing, site isolation, certificate validation,
  signature verification, the config certificate pin.
- A guard that fails *open* where it should fail closed.
- A way to make the browser accept a configuration package signed by a key other
  than the pinned one.
- A way to make the browser load a native library or DEX it should not.

Explicitly out of scope, and documented as known limitations:

- The use of an Android **debug signing certificate** for the distributed
  artifacts. This is known, documented in [`docs/security-model.md`](docs/security-model.md),
  and the fix is a release key, not a patch.
- Absence of GrapheneOS operating-system protections (`hardened_malloc`, kernel
  dynamic-code restrictions, Verified Boot attestation) on stock Android.
- Vulnerabilities inherited unchanged from Chromium or Vanadium. Report those
  upstream.
- The absence of a security-update process. Also known and documented.

## What to expect

This is a single-maintainer project with no funding and no service-level
commitment. Realistic expectations:

- Acknowledgement when the report is seen.
- An assessment of whether the issue is in this project's changes or upstream's.
- A fix, a documented limitation, or an explanation of why neither is possible.

There is no bounty programme.

## Handling of a confirmed issue

1. The report stays private until a fix or mitigation exists.
2. The fix is developed against the same evidence standard as any other change:
   a reproduction, then the smallest patch that addresses it.
3. Release notes state the issue and the affected versions plainly. Broken
   releases are not deleted, because someone may have recorded their hashes.
4. If the issue is upstream's, the fix is reported there and this project waits
   for the next upstream build rather than patching around it.
