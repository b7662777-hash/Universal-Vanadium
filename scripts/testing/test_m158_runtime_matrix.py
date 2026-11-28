#!/usr/bin/env python3
"""M158 experimental runtime matrix harness (Cases A-D).

Differences from test_m158_avd.py:
  * captures the FULL logcat buffer to a file (the earlier harness kept only
    lines matching a keyword list and the first 70 of them, which is how the
    Phase 2 config lines were lost);
  * records the browser process command line, which is where Vanadium config
    switches are visible if the proto config really was applied;
  * records `dumpsys activity exit-info` and the crash buffer for force-close
    evidence;
  * never touches physical devices.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

ADB = r"C:\Android\Sdk\platform-tools\adb.exe"
PKG = "app.vanadium.universal"
CFG = "app.vanadium.universal.config"
LEGACY = ("app.vanadium.browser", "app.vanadium.config", "app.vanadium.webview")
ACT = f"{PKG}/com.google.android.apps.chrome.Main"

OUT = Path(r"r:\Vanadium Port\10_BUILDS\universal_m158\debugging")
RAW = OUT / "raw_logcat"

TRACE: list[str] = []


def log(msg: str) -> None:
    print(msg, flush=True)
    TRACE.append(msg)


def adb(serial: str, args: list[str], timeout: int = 60) -> subprocess.CompletedProcess[str]:
    cmd = [ADB, "-s", serial] + args
    t0 = time.time()
    try:
        r = subprocess.run(
            cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            errors="replace", timeout=timeout,
        )
        out = (r.stdout or "") + (r.stderr or "")
        rc = r.returncode
    except subprocess.TimeoutExpired as exc:
        out = f"<TIMEOUT after {timeout}s> {exc}"
        rc = -9
    log(f"$ adb {' '.join(args)}  -> exit={rc} ({time.time() - t0:.1f}s)")
    if out.strip():
        for ln in out.strip().splitlines()[:24]:
            log("    " + ln)
    return subprocess.CompletedProcess(cmd, rc, out, "")


def save(name: str, text: str) -> Path:
    RAW.mkdir(parents=True, exist_ok=True)
    p = RAW / name
    p.write_text(text, encoding="utf-8", errors="replace")
    return p


def app_pids(serial: str) -> list[str]:
    r = adb(serial, ["shell", "pidof app.vanadium.universal"])
    return [p for p in r.stdout.split() if p.isdigit()]


def launch(serial: str, url: str = "https://example.com") -> None:
    adb(serial, ["shell", "am", "start", "-W", "-a", "android.intent.action.VIEW", "-d", url, ACT], timeout=60)


def collect(serial: str, case: str) -> None:
    full = adb(serial, ["logcat", "-d", "-v", "threadtime"], timeout=120).stdout
    save(f"{case}_logcat_full.txt", full)
    crash = adb(serial, ["logcat", "-b", "crash", "-d", "-v", "threadtime"], timeout=60).stdout
    save(f"{case}_crash_buffer.txt", crash)
    exit_info = adb(serial, ["shell", "dumpsys", "activity", "exit-info", PKG], timeout=60).stdout
    save(f"{case}_exit_info.txt", exit_info)

    keys = (
        "VanadiumConf", "VanadiumConfigsUtils", "Config app", "proto_config",
        "SUCFilters", "Ruleset", "ruleset", "config-switches", "SUB_",
        "FATAL", "Fatal signal", "SIGSEGV", "SIGABRT", "AndroidRuntime",
        "libc    ", "UnsatisfiedLink", "am_crash", "ANR in",
    )
    hits = [ln for ln in full.splitlines() if any(k in ln for k in keys)]
    save(f"{case}_keylines.txt", "\n".join(hits) + "\n")
    log(f"--- {case}: {len(hits)} key log lines -> {RAW / (case + '_keylines.txt')}")
    for ln in hits[:40]:
        log("  " + ln)

    for pid in app_pids(serial):
        cl = adb(serial, ["shell", f"cat /proc/{pid}/cmdline"], timeout=30).stdout
        save(f"{case}_cmdline_{pid}.txt", cl.replace("\x00", " "))
        flat = " ".join(cl.replace("\x00", " ").split())
        log(f"--- {case} cmdline[{pid}]: {flat[:1500]}")
        if "config-switches" in flat:
            log(f"    >>> CONFIG SWITCHES PRESENT in browser cmdline (pid {pid})")
        else:
            log(f"    >>> no config-switches marker in cmdline (pid {pid})")


def uninstall_all(serial: str) -> None:
    for p in (PKG, CFG) + LEGACY:
        adb(serial, ["uninstall", p], timeout=60)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--serial", default="emulator-5554")
    ap.add_argument("--browser", type=Path,
                    default=Path(r"r:\Vanadium Port\10_BUILDS\universal_m158\experiments\UniversalVanadium-m158-x86_64-exp.apk"))
    ap.add_argument("--cfg227", type=Path,
                    default=Path(r"r:\Vanadium Port\10_BUILDS\universal_m158\experiments\UniversalVanadiumConfig-227-exp.apk"))
    ap.add_argument("--cfg228", type=Path,
                    default=Path(r"r:\Vanadium Port\10_BUILDS\universal_m158\experiments\UniversalVanadiumConfig-228-upgrade-exp.apk"))
    ap.add_argument("--cfgbad", type=Path,
                    default=Path(r"r:\Vanadium Port\10_BUILDS\universal_m158\debugging\config_227_wrongsigner.apk"))
    ap.add_argument("--case", default="all")
    ap.add_argument("--trace-out", type=Path, default=OUT / "runtime_matrix_trace.txt")
    args = ap.parse_args()
    serial = args.serial

    for p in ("ro.product.model", "ro.build.version.release", "ro.build.version.sdk", "ro.product.cpu.abilist"):
        adb(serial, ["shell", "getprop", p])

    uninstall_all(serial)

    def do(case: str) -> None:
        return case in ("all", case.lower())

    # CASE A - browser alone
    if do("a"):
        log("\n===== CASE A: browser alone (no config APK) =====")
        adb(serial, ["install", "-r", str(args.browser)], timeout=600)
        adb(serial, ["shell", "am", "force-stop", PKG], timeout=60)
        adb(serial, ["logcat", "-c"], timeout=60)
        launch(serial)
        time.sleep(10)
        collect(serial, "caseA")

    # CASE B - matching config 227
    if do("b"):
        log("\n===== CASE B: browser + matching Config 227 =====")
        adb(serial, ["install", "-r", str(args.cfg227)], timeout=300)
        adb(serial, ["shell", "pm", "path", CFG], timeout=60)
        adb(serial, ["shell", "am", "force-stop", PKG], timeout=60)
        adb(serial, ["logcat", "-c"], timeout=60)
        launch(serial)
        time.sleep(12)
        collect(serial, "caseB")
        adb(serial, ["shell", "dumpsys", "package", CFG], timeout=60)

    # CASE C - config with a different signer
    if do("c"):
        log("\n===== CASE C: browser + wrongly signed Config 227 =====")
        adb(serial, ["uninstall", CFG], timeout=60)
        adb(serial, ["install", "-r", str(args.cfgbad)], timeout=300)
        adb(serial, ["shell", "am", "force-stop", PKG], timeout=60)
        adb(serial, ["logcat", "-c"], timeout=60)
        launch(serial)
        time.sleep(12)
        collect(serial, "caseC")
        launch(serial, "https://example.com")
        time.sleep(4)
        ui = adb(serial, ["shell", "uiautomator", "dump", "/sdcard/uic.xml"], timeout=60).stdout
        adb(serial, ["pull", "/sdcard/uic.xml", str(OUT / "caseC_ui.xml")], timeout=60)
        save("caseC_uiautomator_stdout.txt", ui)

    # CASE D - version-incompatible config
    if do("d"):
        log("\n===== CASE D: version-incompatible config (228 then downgrade to 227) =====")
        adb(serial, ["uninstall", CFG], timeout=60)
        adb(serial, ["install", "-r", str(args.cfg228)], timeout=300)
        adb(serial, ["shell", "am", "force-stop", PKG], timeout=60)
        adb(serial, ["logcat", "-c"], timeout=60)
        launch(serial)
        time.sleep(12)
        collect(serial, "caseD_228_newer")
        log("--- downgrade to 227 ---")
        adb(serial, ["install", "-r", "-d", str(args.cfg227)], timeout=300)
        adb(serial, ["shell", "am", "force-stop", PKG], timeout=60)
        adb(serial, ["logcat", "-c"], timeout=60)
        launch(serial)
        time.sleep(12)
        collect(serial, "caseD_downgrade")

    log("\n===== final package state =====")
    adb(serial, ["shell", "pm", "list", "packages"], timeout=60)
    args.trace_out.parent.mkdir(parents=True, exist_ok=True)
    args.trace_out.write_text("\n".join(TRACE) + "\n", encoding="utf-8")
    log(f"trace written: {args.trace_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
