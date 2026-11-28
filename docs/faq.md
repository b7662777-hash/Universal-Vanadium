# FAQ

**Is this an official GrapheneOS project?**
No. It is an independent compatibility port. It is not affiliated with, endorsed by, or supported by GrapheneOS.

**Does it rebuild Chromium?**
No. It repacks the official prebuilt Vanadium APK and changes its Java/DEX layer and resources. The native library is carried over untouched and is verified byte-identical to upstream.

**Will it work on my phone?**
It is built for ARM64 and tested on emulators running Android 12 and 14. No ARM64 device has run it. If you install it, you are the test.

**Does it work on Android 9?**
No. The native library requires API 29.

**Android 10, 11, 13?**
Untested. The patches target those levels, but nobody has run them.

**Can I install it alongside the official Vanadium?**
Yes. The package name is different (`app.vanadium.universal`), so Android treats them as separate apps with separate data.

**Do I need the config APK?**
No. The browser runs without it; adblock and the baseline command-line flags are inactive and logcat shows an unverified-config warning.

**Is my data transferred from Vanadium?**
No. Different package means different data directory. Bookmarks, history and passwords do not move.

**Is it as secure as Vanadium on GrapheneOS?**
No, and nobody should claim it is. The browser keeps most of its hardening; the GrapheneOS operating-system protections do not exist on stock Android. See [`security-model.md`](security-model.md).

**Why is it signed with a debug key?**
Because no release key exists. This is a known defect of the artifacts, not an oversight of the documentation. See [`signing-and-package-identity.md`](signing-and-package-identity.md).

**Why 347 MB?**
That is the size of the upstream browser APK plus the compatibility helpers. Chromium's native library is most of it.

**Why is `classes.dex` at exactly 65,536 methods?**
Because the upstream build put it there. A DEX method table is indexed with 16 bits, so that is the maximum. It is the single constraint that shaped the whole repair design — see [`dex-compatibility.md`](dex-compatibility.md).

**Why not just build from source?**
Because a Chromium checkout plus toolchain is over 100 GB, takes hours to build, and was explicitly out of scope for this project.

**Will it receive Chromium security updates?**
No. This tracks one upstream version.

**Can I use it as my daily browser?**
It is an experimental build signed with a debug key. Not recommended.

**Can I contribute without a device?**
Yes: review the patches, correct documentation, or reproduce the build from a fresh upstream download in a different workspace and report what breaks.

**What is the most useful thing I could send?**
A launch result from ARM64 Android 12 hardware, with `adb logcat`. Second most useful: a crash trace from one of the unguarded constructor sites.

**Why does the repository not contain the APK?**
It is too large for Git and its redistribution carries license obligations that have not been resolved. It is staged separately as a release asset candidate.

**Is the patch set complete?**
It covers 235 API references and leaves 20 constructor sites unguarded on purpose, because no crash has named one. That is documented, not hidden.

**Can I verify the APK really contains upstream's engine?**
Yes: extract `lib/arm64-v8a/libchrome.so` from both APKs and compare hashes. That check is in [`provenance.md`](provenance.md).
