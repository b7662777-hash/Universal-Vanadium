# License texts

Verbatim copies of the upstream license files that govern the code this project
derives from. They are reproduced unchanged; do not edit them.

| File | What it is | Applies to |
|---|---|---|
| `LICENSE` | GrapheneOS's short license statement (658 bytes) | Points to GPL-2.0-only and the three exception notes |
| `LICENSE.GPL-2.0` | Full GNU GPL version 2 text | The Vanadium patches and Java code |
| `LICENSE.Apache-2.0-note` | Exception for the Apache-2.0 patent clause | Use of Vanadium code alongside Apache-2.0 code |
| `LICENSE.FTL-note` | Exception for the FreeType credit clause | Use alongside FTL-licensed code |
| `LICENSE.WebView-note` | Statement that apps embedding Vanadium's WebView API are not derivative works | WebView embedding, not the browser |

The repository root `LICENSE` is a byte copy of `LICENSE.GPL-2.0`.

Source: GrapheneOS Vanadium at the commit recorded in
[`../docs/provenance.md`](../docs/provenance.md). If upstream changes these files,
the upstream repository governs and these copies are out of date.

Chromium's own license (BSD-3-Clause plus third-party notices) is not reproduced
here: it ships inside the binary, which this repository does not redistribute. Any
redistribution of the APK must handle those notices separately — see
[`../docs/licensing-and-attribution.md`](../docs/licensing-and-attribution.md) §4.
