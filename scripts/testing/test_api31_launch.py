#!/usr/bin/env python3
"""One-shot launch test of the repaired APKs on the Android 12 (API 31) AVD.

This is the fast feedback loop for the runtime repair work: boot `uv_api31`,
install the repaired browser + config APK, cold-start the main activity and
record whether the process survives.  A crash is captured in three forms:
full logcat, the crash buffer, and `dumpsys activity exit-info`.

It always uses C:\\Android\\Sdk\\platform-tools\\adb.exe.  The legacy
C:\\adb\\adb.exe (v1.0.31) must never be used: mixing adb versions kills the
server and makes installs fail.

Usage:
    python 09_SCRIPTS/testing/test_api31_launch.py --tag repaired7
    python 09_SCRIPTS/testing/test_api31_launch.py --tag repaired7 --no-install
    python 09_SCRIPTS/testing/test_api31_launch.py --tag repaired7 --keep-running
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

ADB = r"C:\Android\Sdk\platform-tools\adb.exe"
EMU = r"C:\Android\Sdk\emulator\emulator.exe"
ROOT = Path(r"R:\Vanadium Port")
OUT = ROOT / "10_BUILDS/universal_m158/debugging"
API31 = OUT / "api31"

PKG = "app.vanadium.universal"
CFG = "app.vanadium.universal.config"
ACT = f"{PKG}/com.google.android.apps.chrome.Main"

BROWSER = OUT / "repaired_browser-x86_64.apk"
CONFIG = OUT / "repaired_config.apk"

# Packages from stock Vanadium / prior experiments that must not shadow ours.
LEGACY = ("app.vanadium.browser", "app.vanadium.config", "app.vanadium.webview")

ENV = os.environ.copy()
ENV["PATH"] = r"C:\Android\Sdk\platform-tools;C:\Android\Sdk\emulator;" + ENV.get("PATH", "")


def run(*args: str, timeout: int = 180, check: bool = False) -> subprocess.CompletedProcess:
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, env=ENV)
    if check and p.returncode != 0:
        print(p.stdout)
        print(p.stderr, file=sys.stderr)
        raise SystemExit(f"command failed ({p.returncode}): {' '.join(args)}")
    return p


def adb(*args: str, timeout: int = 180, check: bool = False) -> str:
    p = run(ADB, *args, timeout=timeout, check=check)
    return (p.stdout or "") + (p.stderr or "")


def attached() -> list[str]:
    out = adb("devices")
    return [ln.split()[0] for ln in out.splitlines()[1:]
            if len(ln.split()) >= 2 and ln.split()[1] == "device"]


def boot_emulator(serial: str, timeout: int = 300) -> None:
    """Start uv_api31 headless if no emulator is attached, then wait for boot."""
    if attached():
        print(f"device already attached: {attached()}")
        return
    print("starting uv_api31 ...")
    log = open(OUT / "emulator_api31_start.log", "w", encoding="utf-8")
    subprocess.Popen(
        [EMU, "-avd", "uv_api31", "-no-window", "-no-audio", "-no-snapshot-save",
         "-gpu", "swiftshader_indirect", "-no-boot-anim"],
        stdout=log, stderr=subprocess.STDOUT, env=ENV,
    )
    deadline = time.time() + timeout
    sys_boot = "sys.boot_completed"
    while time.time() < deadline:
        time.sleep(5)
        if serial in attached():
            # `getprop <key>` prints only the value, i.e. "1"
            if adb("-s", serial, "shell", "getprop", sys_boot).strip().endswith("1"):
                print("boot completed")
                time.sleep(10)
                return
    raise SystemExit("uv_api31 did not finish booting")


def install(serial: str, apk: Path, label: str) -> None:
    if not apk.is_file():
        raise SystemExit(f"missing {label}: {apk}")
    print(f"installing {label}: {apk.name} ({apk.stat().st_size:,} B)")
    p = run(ADB, "-s", serial, "install", "-r", "-d", str(apk), timeout=600)
    txt = (p.stdout or "") + (p.stderr or "")
    print("  " + txt.strip().replace("\n", "\n  "))
    if "Success" not in txt:
        raise SystemExit(f"install failed for {label}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--serial", default="emulator-5554")
    ap.add_argument("--tag", default="repaired")
    ap.add_argument("--browser", type=Path, default=BROWSER)
    ap.add_argument("--config", type=Path, default=CONFIG)
    ap.add_argument("--no-install", action="store_true",
                    help="reuse whatever is already installed")
    ap.add_argument("--wait", type=int, default=40,
                    help="seconds to let the browser start before judging it")
    ap.add_argument("--keep-running", action="store_true",
                    help="do not force-stop the app at the end")
    a = ap.parse_args()

    API31.mkdir(parents=True, exist_ok=True)
    boot_emulator(a.serial)
    serial = a.serial

    print("sdk:", adb("-s", serial, "shell", "getprop", "ro.build.version.sdk").strip())
    for legacy in LEGACY:
        adb("-s", serial, "uninstall", legacy)

    if not a.no_install:
        install(serial, a.browser, "browser")
        install(serial, a.config, "config")

    adb("-s", serial, "shell", "am", "force-stop", PKG)
    adb("-s", serial, "logcat", "-b", "all", "-c")
    adb("-s", serial, "shell", "logcat", "-b", "crash", "-c")

    print("launching ...")
    start = adb("-s", serial, "shell", "am", "start", "-W", "-n", ACT)
    print("  " + start.strip().replace("\n", "\n  "))

    # Poll the process AND crash buffer instead of sleeping blindly after a background service restarts.
    die_at = None
    for i in range(a.wait):
        time.sleep(1)
        pid = adb("-s", serial, "shell", "pidof", PKG).strip()
        if not pid:
            die_at = i + 1
            break
        if "FATAL EXCEPTION" in adb("-s", serial, "logcat", "-b", "crash", "-d"):
            die_at = i + 1
            break
        if i % 10 == 9:
            print(f"  t+{i + 1}s alive (pid {pid})")

    print("collecting logs ...")
    logcat = adb("-s", serial, "logcat", "-b", "all", "-d", "-v", "threadtime")
    crash = adb("-s", serial, "logcat", "-b", "crash", "-d", "-v", "threadtime")
    exitinfo = adb("-s", serial, "shell", "dumpsys", "activity", "exit-info", PKG)
    (API31 / f"{a.tag}_api31_logcat.txt").write_text(logcat, encoding="utf-8")
    (API31 / f"{a.tag}_api31_crash.txt").write_text(crash, encoding="utf-8")
    (API31 / f"{a.tag}_api31_exit_info.txt").write_text(exitinfo, encoding="utf-8")

    alive = adb("-s", serial, "shell", "pidof", PKG).strip()
    has_fatal = ("FATAL EXCEPTION" in crash) or ("am_crash" in logcat and PKG in logcat)
    rendered = any(k in logcat for k in ("Displayed app.vanadium.universal",
                                         "cr_LibraryLoader: Successfully loaded native library",
                                         "CompositorFrame"))
    print()
    print("=" * 70)
    if has_fatal or not alive:
        reason = f"fatal exception in crash log ({len(crash.splitlines())} lines)" if has_fatal else f"process died after ~{die_at}s"
        if has_fatal and alive:
            reason += f" (background pid {alive} still running, e.g. MinidumpJobService)"
        print(f"RESULT: CRASHED - {reason}")
        first = [ln for ln in crash.splitlines() if "E AndroidRuntime" in ln][:10]
        for ln in first:
            print("  " + ln)
        print(f"  crash buffer: {API31 / (a.tag + '_api31_crash.txt')}")
    else:
        print(f"RESULT: process alive (pid {alive})" +
              (" - native library loaded" if rendered else ""))
        if "Displayed app.vanadium.universal" in logcat:
            print("RESULT: activity reported Displayed")
    print("=" * 70)

    if not a.keep_running:
        adb("-s", serial, "shell", "am", "force-stop", PKG)
    return 1 if (has_fatal or not alive) else 0


if __name__ == "__main__":
    sys.exit(main())
