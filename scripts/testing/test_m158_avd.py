#!/usr/bin/env python3
"""Clean, timeout-safe live AVD test harness for Vanadium M158 experiments.

Executes on disposable Android 14 x86_64 emulator (arena_test) with Clean PATH
so C:\\adb\\adb.exe (1.0.31) is never invoked. Never touches physical devices.
"""

from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET

SDK_PT = r"C:\Android\Sdk\platform-tools"
SDK_EMU = r"C:\Android\Sdk\emulator"
ADB = rf"{SDK_PT}\adb.exe"
EMU = rf"{SDK_EMU}\emulator.exe"
ROOT = Path(r"r:\Vanadium Port")

CLEAN_ENV = os.environ.copy()
CLEAN_ENV["PATH"] = f"{SDK_PT};{SDK_EMU};" + CLEAN_ENV.get("PATH", "")


class LocalTestHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = (
            b"<!doctype html><html><head><title>Vanadium LAN Test</title></head>"
            b"<body><h1 id='h'>LAN_OK</h1><script>"
            b"document.getElementById('h').textContent='LAN_JS_OK:'+navigator.userAgent;"
            b"</script></body></html>"
        )
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        pass


def adb(serial: str | None, args: list[str], timeout: int = 30) -> subprocess.CompletedProcess[str]:
    cmd = [ADB] + (["-s", serial] if serial else []) + args
    return subprocess.run(
        cmd,
        env=CLEAN_ENV,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=timeout,
    )


def wait_for_emulator() -> str:
    subprocess.run(["taskkill", "/F", "/IM", "adb.exe"], stdin=subprocess.DEVNULL, capture_output=True)
    time.sleep(1)
    adb(None, ["start-server"], timeout=20)
    devs = adb(None, ["devices"], timeout=10).stdout
    m = re.search(r"(emulator-\d+)\s+device", devs)
    if not m:
        subprocess.Popen(
            [EMU, "-avd", "arena_test", "-no-window", "-no-audio", "-no-boot-anim", "-gpu", "swiftshader_indirect", "-no-snapshot-save"],
            env=CLEAN_ENV,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS,
        )
        deadline = time.time() + 120
        while time.time() < deadline:
            time.sleep(3)
            devs = adb(None, ["devices"], timeout=10).stdout
            m = re.search(r"(emulator-\d+)\s+device", devs)
            if m:
                boot = adb(m.group(1), ["shell", "getprop", "sys.boot_completed"], timeout=10).stdout.strip()
                if boot == "1":
                    return m.group(1)
        raise RuntimeError("Emulator failed to boot cleanly within 120s")
    return m.group(1)


def dump_ui(serial: str, out_xml: Path, out_png: Path | None = None) -> list[dict]:
    adb(serial, ["shell", "uiautomator", "dump", "/sdcard/ui_dump.xml"], timeout=25)
    adb(serial, ["pull", "/sdcard/ui_dump.xml", str(out_xml)], timeout=15)
    if out_png is not None:
        adb(serial, ["shell", "screencap", "-p", "/sdcard/scr.png"], timeout=15)
        adb(serial, ["pull", "/sdcard/scr.png", str(out_png)], timeout=15)
    if not out_xml.exists():
        return []
    root = ET.parse(out_xml).getroot()
    nodes = []
    for n in root.iter("node"):
        txt = n.attrib.get("text", "")
        rid = n.attrib.get("resource-id", "")
        desc = n.attrib.get("content-desc", "")
        bnds = n.attrib.get("bounds", "")
        if txt or desc or any(k in rid.lower() for k in ("button", "url_bar", "fre", "positive", "negative")):
            nodes.append({"text": txt, "desc": desc, "id": rid, "bounds": bnds, "clickable": n.attrib.get("clickable")})
    return nodes


def center_of(bounds: str) -> tuple[int, int] | None:
    m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", bounds)
    if not m:
        return None
    x1, y1, x2, y2 = map(int, m.groups())
    return (x1 + x2) // 2, (y1 + y2) // 2


def filter_log(raw: str) -> list[str]:
    keep = []
    pats = (
        "cr_",
        "Vanadium",
        "vanadium",
        "CustomOSApis",
        "Ruleset",
        "Fatal signal",
        "SIGSEGV",
        "AndroidRuntime",
        "ACCESS_LOCAL_NETWORK",
        "ZygotePreload",
        "LibraryLoader",
        "chromium",
        "WebView",
    )
    for ln in raw.splitlines():
        if any(p in ln for p in pats):
            keep.append(ln)
    return keep


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser-apk", type=Path, required=True)
    parser.add_argument("--config-apk", type=Path)
    parser.add_argument("--webview-apk", type=Path)
    parser.add_argument("--pkg", default="app.vanadium.browser")
    parser.add_argument("--cfg-pkg", default="app.vanadium.config")
    parser.add_argument("--wv-pkg", default="app.vanadium.webview")
    parser.add_argument("--log-out", type=Path, required=True)
    parser.add_argument("--keep-alive", action="store_true")
    args = parser.parse_args()

    out_lines: list[str] = []

    def log(msg: str = "") -> None:
        print(msg, flush=True)
        out_lines.append(msg)

    serial = wait_for_emulator()
    log(f"AVD_SERIAL={serial}")
    for p in ("ro.product.model", "ro.build.version.release", "ro.build.version.sdk", "ro.product.cpu.abilist"):
        log(f"{p}={adb(serial, ['shell', 'getprop', p]).stdout.strip()}")

    # Pre-clean
    for p in (args.pkg, args.cfg_pkg, args.wv_pkg, "app.vanadium.browser", "app.vanadium.config", "app.vanadium.webview", "app.vanadium.universal", "app.vanadium.universal.config"):
        adb(serial, ["uninstall", p], timeout=15)

    # Start local HTTP server on host port 18080 + adb reverse so emulator 127.0.0.1:18080 reaches host
    srv = HTTPServer(("127.0.0.1", 18080), LocalTestHandler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    adb(serial, ["reverse", "tcp:18080", "tcp:18080"], timeout=10)

    ui_dir = ROOT / "11_LOGS" / "avd_captures"
    ui_dir.mkdir(parents=True, exist_ok=True)
    stem = args.log_out.stem

    try:
        # Phase 1: Browser alone (no external Config APK)
        log(f"\n=== PHASE 1: Install {args.browser_apk.name} ALONE ===")
        ins1 = adb(serial, ["install", str(args.browser_apk)], timeout=60)
        log(ins1.stdout.strip() + " " + ins1.stderr.strip())
        adb(serial, ["logcat", "-c"])
        st1 = adb(serial, ["shell", "am", "start", "-W", "-a", "android.intent.action.VIEW", "-d", "https://example.com", f"{args.pkg}/com.google.android.apps.chrome.Main"], timeout=30)
        log(st1.stdout.strip())
        time.sleep(5)
        log("--- Processes (Phase 1) ---")
        log(adb(serial, ["shell", f"ps -A | grep {args.pkg[:14]} || true"]).stdout.strip())
        lc1 = adb(serial, ["logcat", "-d", "-t", "1200", "-v", "time"], timeout=20).stdout
        log("--- Logcat Highlights (Phase 1) ---")
        for ln in filter_log(lc1)[:70]:
            log("  " + ln)

        # Phase 2: With companion Config APK (if supplied)
        if args.config_apk and args.config_apk.exists():
            log(f"\n=== PHASE 2: Install {args.config_apk.name} alongside {args.pkg} ===")
            adb(serial, ["shell", "am", "force-stop", args.pkg])
            ins2 = adb(serial, ["install", str(args.config_apk)], timeout=40)
            log(ins2.stdout.strip() + " " + ins2.stderr.strip())
            adb(serial, ["logcat", "-c"])
            st2 = adb(serial, ["shell", "am", "start", "-W", "-a", "android.intent.action.VIEW", "-d", "https://example.com", f"{args.pkg}/com.google.android.apps.chrome.Main"], timeout=30)
            log(st2.stdout.strip())
            time.sleep(5)
            log("--- Processes (Phase 2) ---")
            log(adb(serial, ["shell", f"ps -A | grep {args.pkg[:14]} || true"]).stdout.strip())
            lc2 = adb(serial, ["logcat", "-d", "-t", "1200", "-v", "time"], timeout=20).stdout
            log("--- Logcat Highlights (Phase 2) ---")
            for ln in filter_log(lc2)[:70]:
                log("  " + ln)

        # Dismiss FRE if present and test HTTPS + LAN URL + Incognito/Settings
        nodes = dump_ui(serial, ui_dir / f"{stem}_ui1.xml", ui_dir / f"{stem}_scr1.png")
        log("\n--- UI Dump 1 ---")
        for n in nodes[:25]:
            log(f"  text={n['text']!r} id={n['id']} bounds={n['bounds']}")
        for label in ("Use without an account", "Accept & continue", "Continue", "Got it", "Allow", "No thanks"):
            match = [n for n in nodes if label.lower() in n["text"].lower()]
            if match:
                c = center_of(match[0]["bounds"])
                if c:
                    log(f"Tapping FRE/Prompt button {match[0]['text']!r} at {c}")
                    adb(serial, ["shell", "input", "tap", str(c[0]), str(c[1])])
                    time.sleep(3)
                    nodes = dump_ui(serial, ui_dir / f"{stem}_ui1b.xml", None)
                    for n in nodes[:20]:
                        log(f"  [after tap] text={n['text']!r} id={n['id']}")

        # Open HTTPS example.com cleanly
        adb(serial, ["shell", "am", "start", "-W", "-a", "android.intent.action.VIEW", "-d", "https://example.com", f"{args.pkg}/com.google.android.apps.chrome.Main"], timeout=25)
        time.sleep(5)
        nodes_https = dump_ui(serial, ui_dir / f"{stem}_https.xml", ui_dir / f"{stem}_https.png")
        log("\n--- UI Dump HTTPS (example.com) ---")
        for n in nodes_https[:30]:
            log(f"  text={n['text']!r} desc={n['desc']!r} id={n['id']}")

        # Test LAN / Localhost LNA (http://127.0.0.1:18080/ and http://10.0.2.2:18080/)
        adb(serial, ["logcat", "-c"])
        adb(serial, ["shell", "am", "start", "-W", "-a", "android.intent.action.VIEW", "-d", "http://127.0.0.1:18080/", f"{args.pkg}/com.google.android.apps.chrome.Main"], timeout=25)
        time.sleep(4)
        nodes_lan = dump_ui(serial, ui_dir / f"{stem}_lan.xml", ui_dir / f"{stem}_lan.png")
        log("\n--- UI Dump LAN (http://127.0.0.1:18080/) ---")
        for n in nodes_lan[:30]:
            log(f"  text={n['text']!r} desc={n['desc']!r} id={n['id']}")
        lc_lan = adb(serial, ["logcat", "-d", "-t", "500", "-v", "time"], timeout=15).stdout
        for ln in filter_log(lc_lan)[:40]:
            log("  [lan_lc] " + ln)

        log("\n--- Processes (End of Browser Session) ---")
        log(adb(serial, ["shell", f"ps -A | grep {args.pkg[:14]} || true"]).stdout.strip())

        if args.webview_apk and args.webview_apk.exists():
            log(f"\n=== PHASE 3: Install {args.webview_apk.name} & inspect WebViewUpdateService ===")
            insw = adb(serial, ["install", str(args.webview_apk)], timeout=50)
            log(insw.stdout.strip() + " " + insw.stderr.strip())
            log(adb(serial, ["shell", "dumpsys", "webviewupdate"], timeout=15).stdout.strip())
    finally:
        srv.shutdown()
        if not args.keep_alive:
            log("\n=== CLEANUP ===")
            for p in (args.pkg, args.cfg_pkg, args.wv_pkg, "app.vanadium.browser", "app.vanadium.config", "app.vanadium.webview"):
                adb(serial, ["uninstall", p], timeout=15)
            rem = adb(serial, ["shell", "pm list packages | grep vanadium || true"]).stdout.strip()
            log(f"Remaining vanadium packages: {rem or 'none'}")
            adb(serial, ["emu", "kill"], timeout=15)
            time.sleep(2)
            adb(None, ["kill-server"], timeout=10)

    args.log_out.parent.mkdir(parents=True, exist_ok=True)
    args.log_out.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
