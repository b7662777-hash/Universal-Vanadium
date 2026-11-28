# Release process

This is the process the project intends to follow. It has **not** been executed: no release has been published, no release key exists, and no release has been tagged.

## 1. What a release would contain

| Item | Notes |
|---|---|
| `repaired_browser.apk` (arm64) | 347 MB; exceeds GitHub's 100 MB per-file limit for repository objects, so it must be a Release asset |
| `repaired_config.apk` | 11.5 MB; optional companion, same signer |
| `SHA256SUMS.txt` | Hashes of both files |
| Release notes | Version, upstream base, what changed, known limitations, verification steps |

The APK is deliberately **not** in Git history. GitHub Release assets allow files up to 2 GB, which is sufficient here; storing binaries in Git history would permanently bloat the repository for every clone.

**Git LFS** is not used and should not be enabled casually: it moves binaries into metered storage with bandwidth quotas, and exceeding them either blocks downloads or incurs charges. For a few hundred megabytes per release, a Release asset is simpler and free. If LFS is ever considered, the storage and bandwidth implications must be explained and approved first.

## 2. Pre-release checklist

Nothing below has been done yet.

- [ ] Launch on ARM64 hardware with logcat captured, and record the result
- [ ] Decide the distribution license question in [`licensing-and-attribution.md`](licensing-and-attribution.md)
- [ ] Generate a dedicated release signing key, offline, with a passphrase
- [ ] Publish the release certificate SHA-256 fingerprint
- [ ] Re-sign both APKs with the release key; update the config pin constant to match
- [ ] Rebuild and re-verify: `classes.dex` method_ids, `check_apiguard.py`, `libchrome.so` identity, `zipalign -P 16`, `apksigner verify`
- [ ] Re-run the API 31 and API 34 test matrices on the release binaries
- [ ] Produce `SHA256SUMS.txt` from the release binaries
- [ ] Write release notes that state the tested configurations and the untested ones

## 3. Versioning

The project tracks the upstream version rather than maintaining its own semantic version. A release would be identified as:

```
158.0.8127.92.0-uv.1
```

where the first four components are the upstream browser version and the suffix counts this project's rebuilds of that base. The APK's `versionName` remains upstream's (`158.0.8127.92.0`) because changing it would mean editing the manifest beyond identity; the release tag carries the suffix instead.

## 4. If a release is published

Order of operations, so that nothing is published before it is checkable:

1. Tag the commit, push the tag.
2. Attach the assets to the GitHub Release, unpublished draft first.
3. Verify the uploaded asset's hash against the local file (download it back and hash it).
4. Publish, then update `checksums/SHA256SUMS.txt` in the repository to include the release binaries' hashes if they differ from the previous release.
5. Announce only the configurations that were actually tested.

## 5. What this repository does not do

* It does not publish anything automatically. There is no release workflow, no tag-triggered upload and no deploy key.
* It does not build the APK in CI. A full rebuild needs the upstream APK, apktool, the Android SDK and a signing key; none of that belongs in a public workflow.
* The only workflow in `.github/workflows/` verifies file checksums. It downloads nothing and publishes nothing.

## 6. Notifying users of problems

If a release is found to be broken or unsafe, the intended practice is: edit the release notes with a warning at the top, publish a fixed release, and leave the broken release visible rather than deleting it — deleting a release whose hash someone recorded makes their verification fail with no explanation.
