# Licensing and attribution

This document records what the upstream licenses say, what this project does about them, and which questions remain open. **It is not legal advice, and the review recorded here is incomplete.**

## 1. Upstream license, as written

`licenses/LICENSE` (GrapheneOS, verbatim):

> Copyright © 2016-2026 GrapheneOS
>
> Vanadium patches are available under the terms of the GNU General Public License version 2 only, according with LICENSE.GPL-2.0. Also see LICENSE.WebView-note, LICENSE.Apache-2.0-note and LICENSE.FTL-note for exceptions from the GPLv2 terms.

Four consequences follow directly from the text:

1. The license is **GPL-2.0-*only***, not "GPL-2.0-or-later".
2. There are **explicit exceptions** to the GPL terms, in three separate files.
3. The exception notes are narrow: they address the Apache-2.0 patent clause, the FreeType credit clause, and the status of WebView-embedding applications.
4. Contributors to Vanadium grant GrapheneOS permission to relicense their changes upstream; that clause does not apply to this project's changes, which GrapheneOS has not accepted.

## 2. What is derived, and under what terms

| Component | Origin | License position |
|---|---|---|
| Chromium engine (`libchrome.so`) | Chromium project, built by GrapheneOS | BSD-3-Clause plus third-party notices embedded in the binary; not relicensed by this project |
| Vanadium Java/DEX code | GrapheneOS | GPL-2.0-only, with the exceptions above |
| Vanadium patches applied to Chromium | GrapheneOS | GPL-2.0-only |
| The 22 patch files in `patches/` | This project | Derivative of GPL-2.0-only Vanadium code: offered under GPL-2.0-only |
| Scripts in `scripts/` | This project | Offered under GPL-2.0-only, for consistency with the derived work |
| Documentation in this repository | This project | Offered under GPL-2.0-only |
| GrapheneOS logos, icons, branding | GrapheneOS | **Not used.** No branding asset is redistributed here. |

The repository's `LICENSE` file is the verbatim GPL-2.0 text, copied byte-for-byte from the upstream `LICENSE.GPL-2.0`. It was not edited, and no additional clause was appended to it.

## 3. Why not a permissive license

Choosing MIT or Apache-2.0 for the patches would be a claim that the project's smali changes are independent of the GPL'd code they modify. They are not: they edit Vanadium's own Java code and are meaningless without it. The Apache-2.0 exception in `LICENSE.Apache-2.0-note` permits Vanadium code to be *used in a work containing* Apache-2.0 code; it does not relicense Vanadium code.

## 4. The unresolved question: redistributing the binary

This is the part that is **not settled**, and this repository does not pretend otherwise.

The project produces a modified APK containing:

* Chromium, under BSD-3-Clause with many third-party components,
* Vanadium's Java layer, under GPL-2.0-only with exceptions,
* this project's changes.

Under GPL-2.0, distributing a binary obliges the distributor to provide the corresponding source. For the Vanadium Java layer, the "source" is the smali/patch form published here, which is as close to source as a binary-repacking project can get. Whether that satisfies the requirement — and how the Chromium BSD notices and third-party acknowledgements inside the binary must be handled in a redistributed APK — has **not** been reviewed by anyone qualified to decide it.

Consequences for this repository:

* The APK is **not** tracked in Git and is **not** committed. It is staged in `release-assets/` of the preparation workspace, for a decision the project owner has to make.
* Publishing it as a GitHub Release asset is a **distribution act** with license obligations attached. That decision is explicitly left open.
* No claim of legal clearance is made anywhere in this repository.

## 5. What has been done

* All five upstream license files are reproduced verbatim in `licenses/`.
* Copyright notices are intact, including the GrapheneOS copyright line.
* Upstream attribution appears in the README, in this document, and in `NOTICE.md`.
* No GrapheneOS trademark, logo or icon is used, and no implication of endorsement is made.
* The provenance of every binary input is recorded in [`provenance.md`](provenance.md), so a reviewer can identify exactly which upstream code is present.

## 6. What has not been done

1. No review of the BSD-3-Clause and third-party notices that must accompany a redistributed Chromium binary.
2. No determination of whether publishing patches plus scripts satisfies GPL-2.0's source requirement for the modified APK.
3. No review of whether the GrapheneOS exceptions change anything for a *modified* binary as opposed to a patch set.
4. No trademark review of the name "Universal Vanadium" — it deliberately avoids the GrapheneOS marks, but that is a design choice, not a clearance.
5. No review of the AOSP debug keystore's terms, which is a separate question from the code licenses.

Anyone who intends to distribute these artifacts publicly should resolve items 1–2 first.

## 7. Upstream references

* `https://github.com/GrapheneOS/Vanadium`
* `https://github.com/GrapheneOS/Vanadium/blob/main/LICENSE`
* `https://github.com/GrapheneOS/Vanadium/blob/main/LICENSE.GPL-2.0`
* `https://grapheneos.org/source`
* `https://grapheneos.org/faq`

The copies in `licenses/` are the versions staged with the upstream artifacts this project was built from. If upstream changes its license files, the copies here will be out of date, and the upstream repository governs.
