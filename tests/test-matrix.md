# Test matrix

## Environments

| ID | Environment | Android | API | Arch | Purpose | Used |
|---|---|---:|---|---|---|---|
| E1 | AVD `uv_api31` | 12 | 31 | x86_64 | Primary compatibility target: the version the port exists for | Yes |
| E2 | AVD `arena_test` | 14 | 34 | x86_64 | Control: prove repairs did not regress the newest tested level | Yes |
| E3 | Samsung Galaxy Tab A7 | 12 | 31 | arm64-v8a | Physical target device | **No** |
| E4 | API 29 / 30 / 33 emulators | 10 / 11 / 13 | 29 / 30 / 33 | x86_64 | Untested API levels | **No** |

AVD configuration: `google_apis` images, x86_64. E1 boots with `-no-window -no-audio -no-snapshot-save -gpu swiftshader_indirect -no-boot-anim`. E1 and E2 are never run simultaneously; both appear as `emulator-5554`.

## Cases

| Case | Environment | Setup | What it checks |
|---|---|---|---|
| C1 | E1 | Browser only, no config | Launch survives without the companion package |
| C2 | E1 | Browser + config 227 | Launch, render, navigation, menu, settings, ruleset |
| C3 | E2 | Browser only | Launch on the newest tested API; expect the unverified-config warning |
| C4 | E2 | Browser + config 227 | Launch, no warnings, ruleset applied |
| C5 | E2 | Browser + config signed by a wrong key | The certificate pin still rejects it |
| C6 | E2 | Config 228 installed over 227 | Upgrade path |
| C7 | E2 | Config 227 downgraded in place over 228 | Platform downgrade behaviour |
| C8 | Both | Fresh install, cold launch | Reproducibility from a clean state |

## Checks

| ID | Check | Method |
|---|---|---|
| K1 | Process survives launch | pid polling for 40 s, `dumpsys activity activities` |
| K2 | Native library loaded | logcat `cr_LibraryLoader: Successfully loaded native library` |
| K3 | Page rendered | screenshot / `Displayed` line in logcat |
| K4 | JavaScript executes | local page writes `JS executed OK` into the DOM |
| K5 | HTTPS works | `https://example.com` intent |
| K6 | App menu opens | UI dump after tapping the menu button |
| K7 | Settings screen renders | UI dump after tapping Settings |
| K8 | Back navigation | `Crash buffer === ''` after Back |
| K9 | Renderer sandbox | three or more sandboxed process entries in `dumpsys` |
| K10 | Config ruleset applied | `Ruleset Data` file present at 9,091,424 bytes |
| K11 | Wrong-signer config rejected | `cr_VanadiumConfParser: not initializing parsing with unverified config package` |
| K12 | DEX budget | `classes.dex` method_ids ≤ 65,536 |
| K13 | Helper correctness | `check_apiguard.py` → `ApiGuard.smali: OK` |
| K14 | Signature | `apksigner verify` v3, certificate `8dcbb98f…` |
| K15 | Alignment | `zipalign -c -P 16` |
| K16 | Native identity | `lib/arm64-v8a/libchrome.so` SHA-256 equals upstream's |

## Coverage

| Android | API | Launch | Render | Menu | Settings | Ruleset |
|---|---:|---|---|---|---|---|
| 10 | 29 | not run | not run | not run | not run | not run |
| 11 | 30 | not run | not run | not run | not run | not run |
| 12 | 31 | pass | pass | pass | pass | pass |
| 13 | 33 | not run | not run | not run | not run | not run |
| 14 | 34 | pass | pass | not re-run in final round | not re-run in final round | pass |

"Not re-run in final round" means the behaviour was seen in earlier rounds but the
final clean-install verification focused on launch, render and ruleset. It is
recorded honestly rather than upgraded to "pass".

## Not in the matrix at all

Downloads, printing, file upload, WebXR, credential manager, autofill, payment
handlers, sync/sign-in, extensions, DevTools, incognito, media playback,
picture-in-picture, cast, accessibility services, RTL, multi-window, foldables,
IME edge cases, long-running stability, memory pressure. None of these has been
exercised on any environment.
