# Checksums

`SHA256SUMS.txt` lists every file tracked in this repository — documentation,
patch set, scripts, license texts — with its SHA-256 digest.

Verify a checkout:

```bash
cd checksums && sha256sum --check --strict SHA256SUMS.txt
```

The CI workflow `.github/workflows/verify-checksums.yml` runs the same check on
every push and pull request, and additionally asserts that exactly 22 patch files
are present. It downloads nothing, builds nothing and publishes nothing.

## What this manifest does not cover

The release binaries. They are not tracked in Git (they are far larger than
GitHub's per-file limit), so they cannot be hashed here. Their hashes live with
the release assets:

* `release-assets/SHA256SUMS.txt` in the preparation workspace
* the release notes of any published release
* [`../docs/provenance.md`](../docs/provenance.md) for the current build

## Why bother, for text files

Because a patch set is the only real evidence of what a binary contains. If a
patch silently changes, the claim "this binary was built from these patches" stops
being checkable. The manifest makes an accidental or unnoticed edit visible.
