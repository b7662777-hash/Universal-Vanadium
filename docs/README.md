# Documentation index

Read in this order if you are new to the project:

| Document | Answers |
|---|---|
| [`../README.md`](../README.md) | What this is, what works, what does not |
| [`project-history.md`](project-history.md) | How it got here, including the mistakes |
| [`architecture.md`](architecture.md) | What is inside the APK and which parts were changed |
| [`android-compatibility.md`](android-compatibility.md) | Why the browser failed on Android 12, and at what scale |
| [`apk-engineering.md`](apk-engineering.md) | How the repairs work at the smali level |
| [`dex-compatibility.md`](dex-compatibility.md) | The 65,536 method-ID ceiling and what it forced |
| [`security-model.md`](security-model.md) | What security is preserved, changed and lost |
| [`signing-and-package-identity.md`](signing-and-package-identity.md) | Package names, the config pin, and why debug signing matters |
| [`build-process.md`](build-process.md) | Toolchain, inputs, commands, timings |
| [`testing.md`](testing.md) | What was run, where, and what the results mean |
| [`known-limitations.md`](known-limitations.md) | Everything unfinished, including the 20 unguarded sites |
| [`troubleshooting.md`](troubleshooting.md) | Symptom → cause |
| [`provenance.md`](provenance.md) | Upstream commit and hashes, and how to verify them |
| [`licensing-and-attribution.md`](licensing-and-attribution.md) | License position and the open questions |
| [`release-process.md`](release-process.md) | What a release would require (none has been made) |
| [`faq.md`](faq.md) | Short answers to the questions that recur |

Related directories: [`../patches/`](../patches/), [`../scripts/`](../scripts/),
[`../tests/`](../tests/), [`../licenses/`](../licenses/), and
[`../ai-playbook/`](../ai-playbook/README.md) for the repeat-this-work guide.

## A note on how these documents are written

Statements here are meant to be traceable to an artifact: a patch file, a recorded
test observation, a hash, or an upstream source. Where something is unknown it says
so, and where a previous project report contradicts a measured value, the measured
value wins and the discrepancy is noted (see [`provenance.md`](provenance.md) §3).
