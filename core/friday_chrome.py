"""FRIDAY's own Chrome — one real Chrome, one profile, signed in once, used everywhere.

WHY THIS EXISTS
    Every time FRIDAY had to click or type on a site (browser_control, the web
    agent, Gemini) Playwright launched Chrome for it. That Chrome was a stranger:
    a profile with no Google account, no bookmarks, no passwords, a yellow
    "unsupported command-line flag" bar across the top, and the
    old image feature had a second profile of its own. The user saw "a Chrome opened from zero" every
    time, and signing in once did not help the next feature.

    The user's everyday Chrome profile cannot be used for this: since Chrome 136
    Chrome refuses remote control of its default profile (so malware cannot read
    the cookies through it), and while that Chrome is open its profile is locked
    anyway.

WHAT IT DOES NOW
    One dedicated profile, profiles_home()/chrome (the folder FRIDAY already
    used, so whatever was signed in there stays). FRIDAY starts the real
    chrome.exe on it — no automation flags, so no warning bar — with a remote
    debugging port on 127.0.0.1 only, and every feature ATTACHES to that one
    browser instead of launching its own. The user signs in to Chrome (Google
    sync brings their bookmarks, passwords and extensions) and to sites like
    Gemini ONCE, and from then on every FRIDAY feature finds them signed in.
    Closing FRIDAY's session only disconnects; the window and its tabs stay.

Thread-safe, blocking; call it off the Qt thread (Playwright callers wrap it in
asyncio.to_thread).
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import json
import os
import platform
import shutil
import socket
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

from core.identity import profiles_home as _profiles
PROFILE = _profiles() / "chrome"
_PORT_FILE = PROFILE / "friday_debug_port.txt"
_LOG = _profiles() / "friday_chrome.log"
_lock = threading.Lock()
_OS = platform.system()
_fresh = False     # set when ensure() has just started Chrome: its first window gets hidden


def chrome_exe() -> str | None:
    """The installed Google Chrome (not Playwright's bundled Chromium)."""
    if _OS == "Windows":
        roots = [os.environ.get(k, "") for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
        for root in filter(None, roots):
            p = Path(root) / "Google" / "Chrome" / "Application" / "chrome.exe"
            if p.exists():
                return str(p)
        return shutil.which("chrome") or shutil.which("chrome.exe")
    if _OS == "Darwin":
        p = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
        return str(p) if p.exists() else None
    for name in ("google-chrome", "google-chrome-stable", "chromium-browser", "chromium"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _alive(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1.5) as r:
            return "Browser" in json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return False


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _saved_port() -> int | None:
    try:
        return int(_PORT_FILE.read_text(encoding="utf-8").strip())
    except Exception:
        return None


def endpoint_if_running() -> str | None:
    port = _saved_port()
    return f"http://127.0.0.1:{port}" if port and _alive(port) else None


def ensure(start_url: str = "") -> str:
    """The CDP address of FRIDAY's Chrome, starting it if it is not running.

    Raises RuntimeError with a sentence for the user when it cannot.
    """
    global _fresh
    with _lock:
        running = endpoint_if_running()
        if running:
            return running
        exe = chrome_exe()
        if not exe:
            raise RuntimeError("Google Chrome bu bilgisayarda bulunamadı.")
        PROFILE.mkdir(parents=True, exist_ok=True)
        port = _free_port()
        args = [
            exe,
            f"--user-data-dir={PROFILE}",
            f"--remote-debugging-port={port}",
            "--remote-debugging-address=127.0.0.1",
            "--no-first-run",
            "--no-default-browser-check",
            # Background windows (Gemini) live minimised; without these Chrome would slow
            # a hidden page down and its live updates would stall.
            "--disable-backgrounding-occluded-windows",
            "--disable-renderer-backgrounding",
            "--disable-background-timer-throttling",
            # FRIDAY's Chrome works out of sight: it starts off-screen and is
            # minimised as soon as it answers. A window comes forward only when
            # the user is needed (a sign-in, a CAPTCHA) or asks to see it.
            "--window-position=-32000,-32000",
            "--window-size=1440,900",
        ] + ([start_url] if start_url else [])
        _LOG.parent.mkdir(parents=True, exist_ok=True)
        big = _LOG.exists() and _LOG.stat().st_size > 2_000_000      # Chrome writes into it for as long as it runs
        log = open(_LOG, "wb" if big else "ab")
        log.write(f"\n--- {time.ctime()} starting FRIDAY Chrome on port {port}\n".encode())
        log.flush()
        flags = 0
        if _OS == "Windows":
            flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        try:
            subprocess.Popen(args, stdout=log, stderr=log, creationflags=flags,
                             close_fds=True)
        finally:
            log.close()          # the child keeps its own handle
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            if _alive(port):
                _PORT_FILE.write_text(str(port), encoding="utf-8")
                _fresh = True
                return f"http://127.0.0.1:{port}"
            time.sleep(0.4)
        # A Chrome already open on this profile (from before this version)
        # swallows the new launch: the address never answers.
        raise RuntimeError(
            "FRIDAY'in Chrome'u başlatılamadı. FRIDAY profiliyle açık eski bir Chrome "
            "penceresi varsa kapatıp tekrar dene (ayrıntı: " + str(_LOG) + ").")


def hush() -> int:
    """FRIDAY closes: her own Chrome stays for the next time, but nothing in it plays on. → pages that were asked."""
    import json
    import urllib.request

    from websockets.sync.client import connect
    here = endpoint_if_running()
    if not here:
        return 0
    with urllib.request.urlopen(here + "/json/list", timeout=1) as answer:      # noqa: S310 - this computer's own port
        pages = [p for p in json.load(answer) if p.get("type") == "page" and p.get("webSocketDebuggerUrl")]
    for page in pages:
        try:
            with connect(page["webSocketDebuggerUrl"], open_timeout=1, close_timeout=.2, max_size=None) as line:
                line.send(json.dumps({"id": 1, "method": "Runtime.evaluate",
                                      "params": {"expression": "document.querySelectorAll('video,audio').forEach(e => e.pause())"}}))
                line.recv(timeout=1)
        except Exception as exc:                                              # noqa: BLE001 - a page that is just closing
            _swallowed(exc)
    return len(pages)


async def attach(pw):
    """Connect a Playwright instance to FRIDAY's Chrome: (browser, context)."""
    import asyncio
    global _fresh
    endpoint = await asyncio.to_thread(ensure)
    browser = await pw.chromium.connect_over_cdp(endpoint, timeout=30_000)
    context = browser.contexts[0] if browser.contexts else await browser.new_context()
    if _fresh:
        _fresh = False
        for page in list(context.pages):
            await set_window(context, page, "hidden")
    return browser, context


async def set_window(context, page, state: str) -> bool:
    """Hide ("hidden") or bring forward ("shown") the window holding `page`.

    Shown restores it AND moves it onto the screen, since a hidden window was
    parked off-screen and "restore" alone would put it back there.
    """
    try:
        cdp = await context.new_cdp_session(page)
        wid = (await cdp.send("Browser.getWindowForTarget"))["windowId"]
        if state == "hidden":
            # Off the screen AND minimised: either alone can fail (Windows may
            # pull a far-away window back onto a display; some desktops have no
            # minimise), together the window is out of sight on all of them.
            try:
                await cdp.send("Browser.setWindowBounds",
                               {"windowId": wid, "bounds": {"windowState": "normal"}})
                await cdp.send("Browser.setWindowBounds",
                               {"windowId": wid, "bounds": {"left": -32000, "top": -32000}})
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
            await cdp.send("Browser.setWindowBounds",
                           {"windowId": wid, "bounds": {"windowState": "minimized"}})
        else:
            await cdp.send("Browser.setWindowBounds",
                           {"windowId": wid, "bounds": {"windowState": "normal"}})
            await cdp.send("Browser.setWindowBounds",
                           {"windowId": wid, "bounds": {"left": 80, "top": 60,
                                                         "width": 1440, "height": 900}})
            await page.bring_to_front()
        await cdp.detach()
        return True
    except Exception:
        return False
