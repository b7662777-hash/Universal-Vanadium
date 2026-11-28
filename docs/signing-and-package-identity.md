# Signing and package identity

## 1. What changed

| Attribute | Upstream | This port |
|---|---|---|
| Browser package | `app.vanadium.browser` | `app.vanadium.universal` |
| Config package | `app.vanadium.config` | `app.vanadium.universal.config` |
| Browser signer | GrapheneOS key | Android debug certificate, `8dcbb98f…88be` |
| Config signer | GrapheneOS key (`c6adb8b8…`) | same debug certificate |
| Signature scheme | v2 + v3 | v3 (v2 not enabled) |

Version and version code are retained from upstream (`158.0.8127.92.0`, `812709204`) so the build identifies which upstream release it derives from.

## 2. Why the package had to change

The repaired APK cannot be signed with GrapheneOS's key, so Android would refuse to install it as an update over an official Vanadium — the signatures do not match. Two options exist:

* uninstall the official browser and install the modified one under the same package name, or
* use a different package name so both can coexist.

The project uses the second. A side effect is that user data does not transfer from official Vanadium: different package means different data directory, different profile, different saved passwords.

## 3. Why a certificate pin still exists

Vanadium's config package is a separate APK; the browser reads adblock rules and command-line flags from it and must decide whether to trust it. Upstream does this by comparing the config APK's signing certificate digest against a 32-byte constant embedded in the browser's DEX.

The port keeps that mechanism and changes only the constant, so the expected signer becomes the project certificate:

```smali
# upstream: GrapheneOS config signer
# c6adb8b8…

# this port
# 8dcbb98fb6d14b576ebfb3c1d29a8c32e49b8dc30ce214fa9b6c1dc86fd388be
```

The check itself is untouched. Evidence that it is still enforced comes from a deliberately mis-signed config package (`config_227_wrongsigner.apk`), which the browser refuses on both API 31 and API 34:

```
W cr_VanadiumConfParser: not initializing parsing with unverified config package
```

The config package name is changed in the same place, because the browser looks up a specific package and the port's config package has a new name.

## 4. Why the pin's value is limited here

A certificate pin is only as strong as the key it anchors to. In this port it anchors to an Android **debug** certificate:

* Debug keys are created by tooling for development, with no meaningful protection.
* The same debug identity can be used to sign another APK, which Android will then treat as a legitimate update to this package.
* The pin therefore prevents *accidental* cross-installation (for example, applying the official GrapheneOS config APK to this browser), not a determined attacker.

This does not make the port worse than an unsigned build — the pin still excludes the entire world except holders of the project key — but it must not be described as a trust anchor. See [`security-model.md`](security-model.md).

## 5. What a real release signature would require

Not done, and out of scope for this repository preparation:

1. Generate an RSA-4096 or EC P-256 release key offline, with a strong passphrase, stored on removable media or in a hardware token.
2. Publish the certificate SHA-256 fingerprint in the repository and in release notes.
3. Sign with v2 + v3 enabled, verify with `apksigner verify --print-certs`.
4. Never re-use the key for anything else, and document a rotation plan.
5. Re-sign the config package with the same key so the pin continues to make sense, and update the pin constant accordingly.

Until that exists, every artifact of this project is a development build in the strict sense of the word.

## 6. Verifying an artifact you have

```bash
# certificate and scheme
apksigner verify --print-certs repaired_browser.apk

# expected
#   Signer #1 certificate DN: C=US, O=Android, CN=Android Debug
#   Signer #1 certificate SHA-256 digest: 8dcbb98fb6d14b576ebfb3c1d29a8c32e49b8dc30ce214fa9b6c1dc86fd388be

# package identity and API levels
aapt2 dump badging repaired_browser.apk | head -4
#   package: name='app.vanadium.universal' versionCode='812709204' versionName='158.0.8127.92.0'
#   minSdkVersion:'29'
#   targetSdkVersion:'36'

# 16 KiB page alignment
zipalign -c -P 16 -v 4 repaired_browser.apk
```

A signature that verifies against the debug certificate tells you the file is intact *relative to that certificate*. It does not tell you who built it. The SHA-256 published with the release is the stronger claim, and the patches in this repository are the strongest one: they state exactly what the binary is supposed to contain.
