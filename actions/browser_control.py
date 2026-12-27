
from __future__ import annotations
from core.swallowed import note as _swallowed

import asyncio
import concurrent.futures
import copy
import hashlib
import json
import importlib.util
import os
import platform
import re
import shutil
import subprocess
import threading
import webbrowser
from pathlib import Path
from urllib.parse import quote_plus, urlsplit
from core.identity import profiles_home
from typing import TYPE_CHECKING, Optional

from core import appidentity, outcome

# Importing playwright cost 198 ms at every launch, paid by action discovery
# whether or not a browser was ever opened. It is the second-largest import in
# the project after pyautogui, and together the two were 78% of all module
# import time on the boot path.
#
# WHY THIS STILL RAISES WHEN PLAYWRIGHT IS MISSING
#     The eager import had a second job nobody wrote down: when playwright was
#     absent this module failed to load, action_loader dropped it, and the model
#     was never offered a browser tool it could not serve. Deferring the import
#     without keeping that would declare `browser_control` on a machine that
#     cannot run it — the model would call it, get an exception, and describe a
#     page it never opened. Exactly the failure mode this project spent an earlier release
#     removing from local engines.
#
#     So the check stays at module scope and still stops the module loading; it
#     just asks find_spec instead of executing the package. 1 ms instead of 198,
#     same outcome, and a sentence that says what to install.
if importlib.util.find_spec("playwright") is None:      # pragma: no cover
    raise ImportError(
        "browser_control needs playwright, which is not installed. "
        "Run: pip install playwright  &&  playwright install chromium"
    )

# Annotations only — `from __future__ import annotations` above makes every one
# of them a string, so these names are never looked up at runtime and cost
# nothing outside a type checker.
if TYPE_CHECKING:
    from playwright.async_api import BrowserContext, Page, Playwright

# WHY THIS FILE DOES NOT USE core/lazyimport.py's LazyModule LIKE THE OTHERS
#     Every other deferral in this project stands a proxy in for a whole module,
#     because the call sites say `pyautogui.press(...)` and a proxy answers that
#     the same way the module would. What this file needs are two SYMBOLS out of
#     a module: a factory function, and an exception class used in `except`.
#
#     `except` will not take a proxy. It requires a real class inheriting from
#     BaseException, checked by the interpreter at the moment the exception is
#     raised, and a LazyModule there raises TypeError instead of catching
#     anything — the original error then disappears underneath a complaint about
#     the except clause. So these two are bound as real globals instead.
#
# PlaywrightTimeout starts as a private class that is never raised, so an
# `except PlaywrightTimeout:` somehow reached before a session exists catches
# nothing rather than failing that same way.
class _PlaywrightNotLoaded(Exception):
    """Placeholder exception — declared so `except` clauses stay valid, and
    deliberately never raised anywhere."""


async_playwright = None
PlaywrightTimeout: type[BaseException] = _PlaywrightNotLoaded


def _load_playwright() -> None:
    """Import playwright and bind the two runtime symbols. Idempotent."""
    global async_playwright, PlaywrightTimeout
    if async_playwright is not None:
        return
    from playwright.async_api import (          # noqa: PLC0415 — deliberate
        async_playwright as _ap,
        TimeoutError as _timeout,
    )
    async_playwright = _ap
    PlaywrightTimeout = _timeout


_OS = platform.system()   # "Windows" | "Darwin" | "Linux"

def _normalize_url(url: str) -> str:
    """
    Bare words like "instagram" → "https://instagram.com"
    Domains like "instagram.com" → "https://instagram.com"
    Full URLs pass through unchanged.
    """
    url = url.strip()
    # Trailing sentence punctuation is never part of an address, and it arrives
    # more often than anyone would guess: a name lifted out of a sentence brings
    # the full stop with it, and youtube.com/@name./videos opens an error page
    # that looks like a page. Stripping it costs nothing and is true of every
    # site in every language.
    url = url.rstrip(".,;:!?'\"")
    if not url or url.casefold() == "about:blank":
        return "about:blank"
    if "://" not in url:
        # A host:port is a useful local development address, not a URI scheme.
        if re.match(r"^[^/:]+:\d+(?:/|$)", url):
            url = "https://" + url
        elif re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", url):
            raise ValueError("Tarayıcı yalnız HTTP ve HTTPS adreslerini açabilir.")
        else:
            # No dot at all → assume .com (e.g. "instagram" → "instagram.com").
            if "." not in url:
                url = url + ".com"
            url = "https://" + url
    parsed = urlsplit(url)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise ValueError("Tarayıcı yalnız HTTP ve HTTPS adreslerini açabilir.")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Adres içinde kullanıcı adı veya parola kullanılamaz.")
    return url


def _real_profile_dir(browser: str) -> str:
    home  = Path.home()
    local = os.environ.get("LOCALAPPDATA", "")
    roam  = os.environ.get("APPDATA", "")

    candidates: list[Path] = []

    if _OS == "Windows":
        m = {
            "chrome":   [Path(local) / "Google"          / "Chrome"          / "User Data"],
            "brave":    [Path(local) / "BraveSoftware"    / "Brave-Browser"   / "User Data"],
            "vivaldi":  [Path(local) / "Vivaldi"          / "User Data"],
            "opera":    [Path(roam)  / "Opera Software"   / "Opera Stable",
                         Path(local) / "Opera Software"   / "Opera Stable"],
            "operagx":  [Path(roam)  / "Opera Software"   / "Opera GX Stable",
                         Path(local) / "Opera Software"   / "Opera GX Stable"],
        }
        candidates = m.get(browser, [])

    elif _OS == "Darwin":
        lib = home / "Library" / "Application Support"
        m = {
            "chrome":   [lib / "Google"             / "Chrome"],
            "brave":    [lib / "BraveSoftware"       / "Brave-Browser"],
            "vivaldi":  [lib / "Vivaldi"],
            "opera":    [lib / "com.operasoftware.Opera"],
            "operagx":  [lib / "com.operasoftware.OperaGX"],
        }
        candidates = m.get(browser, [])

    elif _OS == "Linux":
        cfg = home / ".config"
        m = {
            "chrome":   [cfg / "google-chrome", cfg / "chromium"],
            "brave":    [cfg / "BraveSoftware" / "Brave-Browser"],
            "vivaldi":  [cfg / "vivaldi"],
            "opera":    [cfg / "opera"],
            "operagx":  [cfg / "opera-gx"],
        }
        candidates = m.get(browser, [])

    for p in candidates:
        if p.exists():
            print(f"[Browser] ✅ Real profile found for {browser}: {p}")
            return str(p)

    fallback = profiles_home() / browser
    fallback.mkdir(parents=True, exist_ok=True)
    print(f"[Browser] ⚠️  Real profile not found for {browser}, using: {fallback}")
    return str(fallback)

def _firefox_profile_dir() -> Optional[str]:
    home = Path.home()

    if _OS == "Windows":
        base = Path(os.environ.get("APPDATA", "")) / "Mozilla" / "Firefox"
    elif _OS == "Darwin":
        base = home / "Library" / "Application Support" / "Firefox"
    else:
        base = home / ".mozilla" / "firefox"

    ini = base / "profiles.ini"
    if not ini.exists():
        return None

    current: dict[str, str] = {}
    default_path: Optional[str] = None

    for line in ini.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if line.startswith("["):
            p = current.get("Path", "")
            if p and current.get("Default") == "1":
                is_rel = current.get("IsRelative", "1") == "1"
                default_path = str(base / p) if is_rel else p
            current = {}
        elif "=" in line:
            k, _, v = line.partition("=")
            current[k.strip()] = v.strip()

    p = current.get("Path", "")
    if p and current.get("Default") == "1":
        is_rel = current.get("IsRelative", "1") == "1"
        default_path = str(base / p) if is_rel else p

    if default_path and Path(default_path).exists():
        print(f"[Browser] Firefox real profile: {default_path}")
        return default_path
    return None

def _find_opera_windows() -> Optional[str]:
    local  = os.environ.get("LOCALAPPDATA", "")
    prog   = os.environ.get("PROGRAMFILES", "")
    prog86 = os.environ.get("PROGRAMFILES(X86)", "")

    candidates = [
        Path(local)  / "Programs" / "Opera"    / "opera.exe",
        Path(local)  / "Programs" / "Opera GX" / "opera.exe",
        Path(prog)   / "Opera"    / "opera.exe",
        Path(prog86) / "Opera"    / "opera.exe",
    ]
    for p in candidates:
        if p.exists():
            print(f"[Browser] Opera found at: {p}")
            return str(p)

    try:
        import winreg
        keys = [
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\opera.exe",
            r"SOFTWARE\Clients\StartMenuInternet\OperaStable\shell\open\command",
            r"SOFTWARE\Clients\StartMenuInternet\OperaGXStable\shell\open\command",
            r"SOFTWARE\Clients\StartMenuInternet\opera\shell\open\command",
        ]
        for key_path in keys:
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    k   = winreg.OpenKey(hive, key_path)
                    val = winreg.QueryValue(k, None)
                    winreg.CloseKey(k)
                    exe = val.strip().strip('"').split('"')[0].split(" --")[0].strip()
                    if exe and Path(exe).exists():
                        print(f"[Browser] Opera found via registry: {exe}")
                        return exe
                except Exception:
                    continue
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)

    return shutil.which("opera") or None

def _find_exe_windows(prog_name: str) -> Optional[str]:
    try:
        import winreg
        paths_to_try = [
            rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{prog_name}.exe",
            rf"SOFTWARE\Clients\StartMenuInternet\{prog_name}\shell\open\command",
        ]
        for key_path in paths_to_try:
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    k   = winreg.OpenKey(hive, key_path)
                    val = winreg.QueryValue(k, None)
                    winreg.CloseKey(k)
                    exe = val.strip().strip('"').split('"')[0].split(" --")[0].strip()
                    if exe and Path(exe).exists():
                        return exe
                except Exception:
                    continue
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    return None

_BROWSER_SPECS: dict[str, dict] = {
    "Windows": {
        "chrome":   {"engine": "chromium", "channel": "chrome",  "bins": []},
        "firefox":  {"engine": "firefox",  "channel": None,      "bins": ["firefox.exe"]},
        "opera":    {"engine": "chromium", "channel": None,      "bins": ["opera.exe"],  "special": "opera_windows"},
        "operagx":  {"engine": "chromium", "channel": None,      "bins": [],             "special": "opera_windows"},
        "brave":    {"engine": "chromium", "channel": None,      "bins": ["brave.exe"]},
        "vivaldi":  {"engine": "chromium", "channel": None,      "bins": ["vivaldi.exe"]},
        "safari":   None,
    },
    "Darwin": {
        "chrome":   {"engine": "chromium", "channel": "chrome",  "bins": []},
        "firefox":  {"engine": "firefox",  "channel": None,      "bins": ["firefox"]},
        "opera":    {"engine": "chromium", "channel": None,      "bins": ["opera"]},
        "operagx":  {"engine": "chromium", "channel": None,      "bins": ["opera"]},
        "brave":    {"engine": "chromium", "channel": None,      "bins": ["brave browser", "brave"]},
        "vivaldi":  {"engine": "chromium", "channel": None,      "bins": ["vivaldi"]},
        "safari":   {"engine": "webkit",   "channel": None,      "bins": []},
    },
    "Linux": {
        "chrome":   {"engine": "chromium", "channel": None,
                     "bins": ["google-chrome", "google-chrome-stable", "chromium-browser", "chromium"]},
        "firefox":  {"engine": "firefox",  "channel": None, "bins": ["firefox"]},
        "opera":    {"engine": "chromium", "channel": None, "bins": ["opera", "opera-stable"]},
        "operagx":  {"engine": "chromium", "channel": None, "bins": ["opera", "opera-stable"]},
        "brave":    {"engine": "chromium", "channel": None, "bins": ["brave-browser", "brave"]},
        "vivaldi":  {"engine": "chromium", "channel": None, "bins": ["vivaldi-stable", "vivaldi"]},
        "safari":   None,
    },
}

_ALIASES: dict[str, str] = {
    "google chrome":   "chrome",
    "google-chrome":   "chrome",
    # Edge is not used by FRIDAY at all (the user's choice): any request for it,
    # or a system whose default browser is Edge, gets Chrome.
    "edge":            "chrome",
    "microsoft edge":  "chrome",
    "ms edge":         "chrome",
    "msedge":          "chrome",
    "mozilla firefox": "firefox",
    "opera gx":        "operagx",
    "opera_gx":        "operagx",
}


def _resolve_browser(name: str) -> dict | None:
    name   = _ALIASES.get(name.lower().strip(), name.lower().strip())
    os_map = _BROWSER_SPECS.get(_OS, {})
    spec   = os_map.get(name)
    if spec is None:
        return None

    engine  = spec["engine"]
    channel = spec.get("channel")
    bins    = spec.get("bins", [])
    exe     = None

    if spec.get("special") == "opera_windows":
        exe = _find_opera_windows()
        if not exe:
            print(f"[Browser] ⚠️  Opera executable not found on Windows.")
        return {"engine": engine, "exe": exe, "channel": channel}

    for b in bins:
        found = shutil.which(b)
        if found:
            exe = found
            break

    if not exe and _OS == "Darwin":
        app_names = {
            "chrome":  ["Google Chrome.app"],
            "firefox": ["Firefox.app"],
            "opera":   ["Opera.app", "Opera GX.app"],
            "brave":   ["Brave Browser.app"],
            "vivaldi": ["Vivaldi.app"],
        }
        for app in app_names.get(name, []):
            app_dir = Path("/Applications") / app / "Contents" / "MacOS"
            if app_dir.exists():
                found_bins = list(app_dir.iterdir())
                if found_bins:
                    exe = str(found_bins[0])
                    break

    if not exe and _OS == "Windows" and not channel:
        exe = _find_exe_windows(name)

    return {"engine": engine, "exe": exe, "channel": channel}


def _detect_default_browser() -> str:
    try:
        if _OS == "Windows":
            import winreg
            k = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\Shell\Associations"
                r"\UrlAssociations\http\UserChoice",
            )
            prog_id = winreg.QueryValueEx(k, "ProgId")[0].lower()
            winreg.CloseKey(k)
            for kw in ("firefox", "opera", "brave", "vivaldi", "chrome"):
                if kw in prog_id:
                    return kw
        elif _OS == "Darwin":
            out = subprocess.run(
                ["defaults", "read",
                 "com.apple.LaunchServices/com.apple.launchservices.secure",
                 "LSHandlers"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
            ).stdout.lower()
            for kw in ("firefox", "opera", "brave", "vivaldi", "safari", "chrome"):
                if kw in out:
                    return kw
        elif _OS == "Linux":
            out = subprocess.run(
                ["xdg-settings", "get", "default-web-browser"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
            ).stdout.lower()
            for kw in ("firefox", "opera", "brave", "vivaldi", "chrome"):
                if kw in out:
                    return kw
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    return "chrome"


_SEARCH_ENGINES: dict[str, str] = {
    "google":     "https://www.google.com/search?q=",
    "youtube":    "https://www.youtube.com/results?search_query=",
    "bing":       "https://www.bing.com/search?q=",
    "duckduckgo": "https://duckduckgo.com/?q=",
    "yandex":     "https://yandex.com/search/?text=",
}

_MAC_APP_NAMES: dict[str, str] = {
    "chrome":  "Google Chrome",
    "firefox": "Firefox",
    "opera":   "Opera",
    "operagx": "Opera GX",
    "brave":   "Brave Browser",
    "vivaldi": "Vivaldi",
    "safari":  "Safari",
}

# Windows registry lookup names for browsers whose spec has no explicit binary
_WIN_EXE_HINTS: dict[str, str] = {"chrome": "chrome"}


# Chromium builds the accessibility tree for a PAGE only when it believes
# something is listening. Nothing an outside program can do convinces it — both
# a UIA walk and a WM_GETOBJECT probe were tried against a running browser and
# returned the same empty panes.
#
# But the browser we START is ours to configure, and one flag changes the whole
# picture. Measured on Chrome, same page, same profile:
#
#     plain                                21 elements, page text: 4
#     --force-renderer-accessibility       25 elements, page text: 7,
#                                          including a clickable link
#
# That is the difference between a page the assistant can read and click by
# name, in the user's OWN signed-in browser, and one it has to guess at from a
# screenshot or drive from a second window where nobody is logged in.
#
# It applies only when this launches the browser. A browser already running
# ignores the flag and simply takes the URL, which is correct: we are not
# restarting somebody's browser to gain a feature.
_CHROMIUM_FAMILY = frozenset({"chrome", "opera", "operagx", "brave",
                              "vivaldi"})


def _launch_flags(name: str) -> list[str]:
    return (["--force-renderer-accessibility"]
            if name in _CHROMIUM_FAMILY else [])


def _native_outcome(name: str, url: str) -> str:
    """What a native launch actually established, as opposed to what it asked for.

    THIS RETURNED A SENTENCE SAYING "Opened", AND IT WAS NOT TRUE ENOUGH
        Handing a URL to a browser executable proves one thing: the executable
        started. It proves nothing about the page. The address may 404, redirect
        to a sign-in wall, or - the case that exposed this - be an address the
        model invented because it did not know the real one.

        Asked to open a user's own YouTube channel, the model guessed a path
        that does not exist. The browser opened it, this function answered
        "Opened in operagx: <that address>", and the assistant reported the
        channel as open while the screen showed an error page. A bare success
        sentence is exactly the invitation to invent the rest that the rest of
        this project spent a release removing.

    The browser itself CAN be confirmed, cheaply, from the process table, so
    that part is reported as fact and the page is reported as unconfirmed. Two
    different things, said separately, which is the whole point of the outcome
    vocabulary.
    """
    running = bool(appidentity.running(name))
    if not url:
        if running:
            return outcome.done("browser_control", browser=name, opened=True,
                                verified=True)
        return outcome.unverified(
            "browser_control",
            "the browser was launched but has not appeared in the process list "
            "yet", browser=name)
    return outcome.unverified(
        "browser_control",
        "the address was handed to the browser, which does not report back - "
        "whether the page actually loaded, redirected or does not exist is NOT "
        "known, so it must not be described as open",
        browser=name, url=url, browser_running=running)


def _open_native(url: str, browser_name: Optional[str]) -> str:
    """
    Opens the user's REAL browser normally — with their own profile,
    logged-in accounts and extensions. No automation attaches, so an
    about:blank tab or a blank profile NEVER shows up.
    If url is empty the browser starts with no URL (its own start page /
    session restore) — exactly as if the user had opened it themselves.
    Works on all three of Windows / macOS / Linux.
    """
    url = _normalize_url(url) if url and url.strip() else ""
    if url == "about:blank":
        url = ""

    name = None
    if browser_name:
        name = _ALIASES.get(browser_name.lower().strip(), browser_name.lower().strip())
    elif not url:
        # No URL → only a window will open; needs the default browser's exe
        name = _detect_default_browser()

    # Specific browser → launch its own executable, exactly like the user would.
    if name:
        if _OS == "Darwin":
            app = _MAC_APP_NAMES.get(name)
            if app:
                cmd = ["open", "-a", app] + ([url] if url else [])
                try:
                    subprocess.run(cmd, check=True, timeout=10)
                    return _native_outcome(name, url)
                except Exception as e:
                    print(f"[Browser] 'open -a {app}' failed ({e}), trying binary…")

        spec = _resolve_browser(name)
        exe  = spec.get("exe") if spec else None
        if not exe and _OS == "Windows":
            if name in ("opera", "operagx"):
                exe = _find_opera_windows()
            else:
                exe = _find_exe_windows(_WIN_EXE_HINTS.get(name, name))
        if exe:
            try:
                subprocess.Popen(
                    [exe] + _launch_flags(name) + ([url] if url else []),
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                return _native_outcome(name, url)
            except Exception as e:
                print(f"[Browser] Native launch failed for {name}: {e}")
        print(f"[Browser] '{name}' not found — falling back to default browser.")

    if not url:
        return outcome.failed(
            "browser_control",
            "no browser was found and no address was given to open")

    # Default browser via the OS — exactly like the user clicking a link.
    try:
        if _OS == "Windows":
            os.startfile(url)                       # ShellExecute → default browser
        elif _OS == "Darwin":
            subprocess.run(["open", url], check=True, timeout=10)
        else:
            subprocess.Popen(
                ["xdg-open", url],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        # HANDED TO THE OPERATING SYSTEM, NOT CONFIRMED.
        #
        # os.startfile / open / xdg-open all return as soon as the request is
        # accepted. None of them waits for a browser, and none reports whether
        # the page loaded — the same gap that made open_app say "Opened
        # Spotify." off the back of a shell starting. Unlike the playwright
        # path above there is no page object here to read a url from, so this
        # says what it actually knows.
        return outcome.unverified(
            "browser_control",
            "the address was handed to the system's default browser, which "
            "does not report back - the page is not confirmed open",
            url=url)
    except Exception:
        try:
            if webbrowser.open(url):
                return outcome.unverified(
                    "browser_control",
                    "the address was handed to the default browser, which does "
                    "not report back - the page is not confirmed open",
                    url=url)
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
        return outcome.failed(
            "browser_control",
            "no browser on this system could be opened", url=url)


class _BrowserSession:
    """
    A full session for one browser instance.
    All browsers open on the real profile via launch_persistent_context.
    """

    def __init__(self, browser_name: str):
        self.browser_name = browser_name
        self._spec        = _resolve_browser(browser_name)

        self._loop:    asyncio.AbstractEventLoop | None = None
        self._thread:  threading.Thread | None          = None
        self._ready    = threading.Event()
        self._closing  = threading.Event()
        self._startup_error: Exception | None = None
        self._shutdown_error: Exception | None = None

        self._pw:      Playwright     | None = None
        self._browser = None     # set when attached to FRIDAY's Chrome over CDP
        self._context: BrowserContext | None = None
        self._page:    Page           | None = None
        # "real" when the user's own browser profile was opened, "separate"
        # when their browser was already running and a private automation
        # profile had to be used instead. The difference is every sign-in they
        # have, so it is reported rather than only printed.
        self.profile_kind: str = ""

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._ready.clear()
        self._closing.clear()
        self._startup_error = None
        self._shutdown_error = None
        self._thread = threading.Thread(
            target=self._run_loop, daemon=True,
            name=f"BrowserThread-{self.browser_name}",
        )
        self._thread.start()
        if not self._ready.wait(timeout=20):
            self._closing.set()
            if self._loop and self._loop.is_running():
                self._loop.call_soon_threadsafe(self._loop.stop)
            raise TimeoutError(f"Browser '{self.browser_name}' did not start in time.")
        if self._startup_error:
            raise RuntimeError(f"Browser initialization failed: {self._startup_error}") from self._startup_error

    def _run_loop(self):
        loop = self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        infrastructure = set()
        initialized = False
        initialization = loop.create_task(self._async_init())
        try:
            loop.run_until_complete(initialization)
            # Playwright's connection/transport tasks must remain alive until
            # context.close() and Playwright.stop() have completed.
            infrastructure = asyncio.all_tasks(loop)
            initialized = True
            if not self._closing.is_set():
                # Publish readiness from inside the running loop, not in the
                # gap between run_until_complete() and run_forever().
                loop.call_soon(self._ready.set)
                loop.run_forever()
        except Exception as exc:
            self._startup_error = exc
            self._ready.set()
        finally:
            self._closing.set()
            pending = (asyncio.all_tasks(loop) - infrastructure if initialized
                       else {initialization} if not initialization.done() else set())
            for task in pending:
                task.cancel()
            if pending:
                loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            try:
                loop.run_until_complete(self._async_close())
            except Exception as exc:
                self._shutdown_error = exc
                print(f"[Browser] Cleanup failed: {exc}")
            remaining = asyncio.all_tasks(loop)
            for task in remaining:
                task.cancel()
            if remaining:
                loop.run_until_complete(asyncio.gather(*remaining, return_exceptions=True))
            loop.close()

    async def _async_init(self):
        # The one door into a live session: nothing in this class reaches
        # async_playwright or PlaywrightTimeout without coming through here
        # first, so binding them at this point is enough for the whole file.
        _load_playwright()
        self._pw = await async_playwright().start()

    def run(self, coro, timeout: float = 60) -> str:
        loop = self._loop
        if not loop or not loop.is_running() or self._closing.is_set():
            coro.close()
            raise RuntimeError(f"Session for '{self.browser_name}' is not running.")
        try:
            future = asyncio.run_coroutine_threadsafe(coro, loop)
        except Exception:
            coro.close()
            raise
        try:
            return future.result(timeout=timeout)
        except concurrent.futures.TimeoutError:
            # result(timeout) only stops the caller waiting. Without cancelling
            # the coroutine, a timed-out click/form could still run later.
            future.cancel()
            raise

    def close(self):
        self._closing.set()
        loop = self._loop
        if loop and loop.is_running():
            loop.call_soon_threadsafe(loop.stop)
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=10)
            if self._thread.is_alive():
                raise TimeoutError("Browser shutdown could not be verified.")
        if self._shutdown_error:
            raise RuntimeError("Browser cleanup failed; closure is not verified.") from self._shutdown_error

    async def _async_close(self):
        errors = []
        if self._browser is not None:
            # Attached, not launched: close only FRIDAY's own tab and let go.
            # The window, the user's other tabs and their sign-ins stay.
            try:
                if self._page is not None and not self._page.is_closed():
                    await self._page.close()
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
            try:
                await self._browser.close()     # over CDP this only disconnects
            except Exception as exc:
                errors.append(exc)
            self._browser = None
            self._context = None
        elif self._context:
            try:
                await self._context.close()
            except Exception as exc:
                errors.append(exc)
        if self._pw:
            try:
                await self._pw.stop()
            except Exception as exc:
                errors.append(exc)
        if errors:
            raise RuntimeError("Browser resources could not all be closed.") from errors[0]
        self._context = self._page = self._pw = None

    async def _adopt_page(self) -> Page:
        """
        launch_persistent_context already opens a starting tab.
        Instead of opening a new blank tab (about:blank), it adopts that tab —
        so the user never sees an extra blank tab.
        """
        await asyncio.sleep(0.3)
        pages = self._context.pages
        return pages[0] if pages else await self._context.new_page()

    async def _launch(self):
        """
        Launches the browser with the real user profile.
        Does nothing if the context is already open.
        """
        if self._browser is not None and not self._browser.is_connected():
            # The user closed FRIDAY's Chrome: attach again (it restarts).
            self._browser = self._context = self._page = None
        if self._context is not None:
            return

        if self._spec is None:
            raise RuntimeError(
                f"'{self.browser_name}' bu platformda ({_OS}) desteklenmiyor."
            )

        engine_name = self._spec["engine"]
        exe         = self._spec["exe"]
        channel     = self._spec["channel"]
        engine_obj  = getattr(self._pw, engine_name)

        if engine_name == "firefox":
            profile = _firefox_profile_dir() or str(
                profiles_home() / "firefox"
            )
            kwargs: dict = {
                "headless":    False,
                "slow_mo":     0,
                "viewport":    None,
                "no_viewport": True,
                "timeout":     25_000,
            }
            if exe:
                kwargs["executable_path"] = exe
            try:
                self._context = await engine_obj.launch_persistent_context(profile, **kwargs)
            except Exception as e:
                print(f"[Browser] Firefox real profile failed ({e}), using FRIDAY profile")
                own = str(profiles_home() / "firefox_friday")
                Path(own).mkdir(parents=True, exist_ok=True)
                self._context = await engine_obj.launch_persistent_context(own, **kwargs)

            self._page = await self._adopt_page()
            print(f"[Browser] ✅ Firefox launched")
            return

        if engine_name == "webkit":
            safari_profile = str(profiles_home() / "safari")
            Path(safari_profile).mkdir(parents=True, exist_ok=True)
            kwargs = {
                "headless":    False,
                "slow_mo":     0,
                "viewport":    None,
                "no_viewport": True,
                "timeout":     25_000,
            }
            self._context = await engine_obj.launch_persistent_context(safari_profile, **kwargs)
            self._page = await self._adopt_page()
            print(f"[Browser] ✅ Safari launched")
            return

        # CHROME IS FRIDAY'S OWN CHROME, NOT A NEW ONE EACH TIME.
        #
        # Launching Chrome here gave the user a blank stranger on every task:
        # their real profile cannot be automated (Chrome 136+ refuses, and it
        # is locked while open), so the fallback profile opened with a warning
        # bar and nobody signed in. Now there is one FRIDAY Chrome
        # (core/friday_chrome.py) that the user signs in to once; this session
        # attaches to it and leaves it running when it is done.
        if self.browser_name == "chrome":
            from core import friday_chrome
            try:
                self._browser, self._context = await friday_chrome.attach(self._pw)
                self._page = await self._context.new_page()
                # FRIDAY's Chrome idles out of sight (Gemini drawing works hidden in it).
                # Clicking and typing here is approved by the user on the HUD,
                # so they must be able to SEE the page they approve: bring it up.
                await friday_chrome.set_window(self._context, self._page, "shown")
                self.profile_kind = "friday"
                print("[Browser] ✅ Attached to FRIDAY's Chrome")
                return
            except Exception as e:
                print(f"[Browser] ⚠️  FRIDAY Chrome unavailable ({e}); launching one")
                self._browser = None

        profile = _real_profile_dir(self.browser_name)

        kwargs = {
            "headless":    False,
            "slow_mo":     0,
            "viewport":    None,
            "no_viewport": True,
            "timeout":     25_000,
            "args": [
                "--start-maximized",
                "--no-first-run",
                "--disable-default-apps",
                "--no-default-browser-check",
            ],
        }

        if exe:
            kwargs["executable_path"] = exe
        elif channel:
            kwargs["channel"] = channel
        # Keep the browser's own sandbox. Playwright turns it off by default,
        # which makes Chrome show "unsupported command-line flag: --no-sandbox"
        # and is a real security downgrade for the user's own browser.
        kwargs["chromium_sandbox"] = True

        label = (
            f"{self.browser_name}"
            + (f"/{channel}" if channel else "")
            + (f" @ {exe}" if exe else "")
        )

        # ASK FIRST, INSTEAD OF WAITING 25 SECONDS TO BE TOLD.
        #
        # A Chromium profile can only be open once. If the user already has the
        # browser running — which is the normal state of a browser — then
        # launch_persistent_context on their real profile cannot succeed, and
        # the way it fails is by sitting on the timeout above before raising.
        # Every "open this page" then cost twenty-five seconds of nothing
        # before the fallback even started, and the fallback is a profile with
        # none of their sign-ins in it.
        #
        # Whether the browser is running is a question the process table
        # answers in milliseconds, and core/appidentity was already built to
        # ask it. Knowing up front turns a long silence into an immediate,
        # explainable outcome.
        already = appidentity.running(self.browser_name)
        if already:
            print(f"[Browser] {self.browser_name} is already running "
                  f"({len(already)} processes) — its profile is locked, so the "
                  f"separate automation profile will be used.")
        else:
            try:
                self._context = await engine_obj.launch_persistent_context(profile, **kwargs)
                self._page = await self._adopt_page()
                self.profile_kind = "real"
                print(f"[Browser] ✅ Launched [{label}] profile={profile}")
                return
            except Exception as e:
                print(f"[Browser] ⚠️  Real profile failed for {label}: {e}")

        # The real profile could not be opened (browser already open / locked
        # profile / newer Chrome versions block the real profile under
        # automation). Fall back to a persistent FRIDAY automation profile —
        # accounts logged in here once stay logged in on later sessions too.
        own_profile = str(profiles_home() / self.browser_name)
        Path(own_profile).mkdir(parents=True, exist_ok=True)
        print(f"[Browser] Retrying with FRIDAY profile: {own_profile}")

        try:
            self._context = await engine_obj.launch_persistent_context(own_profile, **kwargs)
            self._page = await self._adopt_page()
            self.profile_kind = "separate"
            print(f"[Browser] ✅ Launched [{label}] with FRIDAY profile "
                  f"(sign-ins persist across sessions)")
        except Exception as e2:
            raise RuntimeError(f"Could not launch {self.browser_name}: {e2}") from e2


    async def _get_page(self) -> Page:
        await self._launch()
        # If somehow page got closed, open a fresh one
        if self._page is None or self._page.is_closed():
            self._page = await self._context.new_page()
            await asyncio.sleep(0.2)
        return self._page

    async def go_to(self, url: str) -> str:

        url      = _normalize_url(url)
        page     = await self._get_page()
        prev_url = page.url

        async def _do_goto(p: Page) -> str:
            """Attempt navigation and return the resulting URL (may still be blank)."""
            try:
                await p.goto(url, wait_until="domcontentloaded", timeout=30_000)
                await asyncio.sleep(0.3)
            except PlaywrightTimeout as _swallowed_exc:
                _swallowed(_swallowed_exc)  # page may have partially loaded — check URL below
            except Exception as e:
                print(f"[Browser] goto exception (non-fatal): {e}")
            return p.url

        result_url = await _do_goto(page)

        if result_url in ("about:blank", "", None, prev_url) and prev_url in ("about:blank", "", None):
            print(f"[Browser] Still blank after goto — retrying on new tab: {url}")
            try:
                new_page   = await self._context.new_page()
                self._page = new_page
                result_url = await _do_goto(new_page)
            except Exception as e:
                print(f"[Browser] New-tab retry failed: {e}")

        if result_url and result_url not in ("about:blank", "", None):
            # Verified, and cheaply: this is the page's OWN url read back after
            # navigation, not the one we asked for. A redirect, a login wall or
            # a captive portal all show up here as a different address, which
            # is exactly what the user needs to hear about.
            #
            # The profile is reported for the same reason. When the user's
            # browser was already running its profile is locked, so the page
            # opens in a separate one where they are signed in to nothing —
            # and a Gmail that asks them to log in looks like a broken
            # assistant unless somebody says why.
            if self.profile_kind == "separate":
                return outcome.unverified(
                    "browser_control",
                    f"the page opened at {result_url}, but "
                    f"{self.browser_name} was already running so its profile "
                    f"was locked - this window uses a separate profile where "
                    f"the user is NOT signed in to anything. Closing "
                    f"{self.browser_name} first would let their own profile be "
                    f"used",
                    opened=result_url, profile="separate")
            return outcome.done("browser_control", opened=result_url,
                                profile=self.profile_kind or "real",
                                verified=True)
        return outcome.failed(
            "browser_control",
            "the page stayed blank - the address may be wrong, or the site may "
            "not have answered", url=url)

    async def search(self, query: str, engine: str = "google") -> str:
        base = _SEARCH_ENGINES.get(engine.lower(), _SEARCH_ENGINES["google"])
        return await self.go_to(base + quote_plus(query))

    async def click(self, selector: str = None, text: str = None) -> str:
        page = await self._get_page()
        try:
            if text:
                await page.get_by_text(text, exact=False).first.click(timeout=8_000)
                return outcome.unverified("browser_control", "click delivered; application result needs inspection", clicked=True)
            if selector:
                await page.click(selector, timeout=8_000)
                return outcome.unverified("browser_control", "click delivered; application result needs inspection", clicked=True)
            return outcome.failed("browser_control",
                                  "no element was named to click")
        except PlaywrightTimeout:
            return outcome.unverified("browser_control", "click timed out; inspect page before retrying", clicked=None)
        except Exception:
            return outcome.unverified("browser_control", "click result unknown; inspect page before retrying", operation="click")

    async def type_text(self, selector: str = None, text: str = "",
                        clear_first: bool = True) -> str:
        page = await self._get_page()
        try:
            el = page.locator(selector).first if selector else page.locator(":focus")
            if clear_first:
                await el.clear()
            await el.type(text, delay=50)
            return await self._typed_result(el, text, clear_first=clear_first)
        except Exception as e:
            return outcome.failed("browser_control", str(e), operation="type")

    async def scroll(self, direction: str = "down", amount: int = 500) -> str:
        page = await self._get_page()
        try:
            y = amount if direction == "down" else -amount
            await page.mouse.wheel(0, y)
            return outcome.unverified("browser_control", "scroll delivered; inspect viewport", scrolled=True)
        except Exception as e:
            return outcome.failed("browser_control", str(e), operation="scroll")

    async def press(self, key: str) -> str:
        page = await self._get_page()
        try:
            await page.keyboard.press(key)
            return outcome.unverified("browser_control", "key delivered; application result needs inspection", pressed=key)
        except Exception:
            return outcome.unverified("browser_control", "key result unknown; inspect before retrying", operation="press")

    async def get_text(self) -> str:
        page = await self._get_page()
        try:
            text = await page.inner_text("body")
            return outcome.untrusted("browser", text[:4_000])
        except Exception as e:
            return outcome.failed("browser_control", str(e), operation="get_text")

    async def get_url(self) -> str:
        page = await self._get_page()
        return outcome.untrusted("browser", page.url)

    async def _typed_result(self, element, text: str, *, clear_first=True) -> str:
        if clear_first:
            try:
                if await element.input_value() == text:
                    return outcome.done("browser_control", typed=True, verified=True)
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)  # contenteditable and script-controlled fields may not expose a value
        return outcome.unverified("browser_control", "text entry requested; final value could not be verified", typed=True)

    async def fill_form(self, fields: dict) -> str:
        page = await self._get_page()
        verified = failed = uncertain = 0
        for selector, value in fields.items():
            try:
                el = page.locator(selector).first
                await el.clear()
                await el.type(str(value), delay=40)
                result = await self._typed_result(el, str(value))
                if result.startswith("status=done "):
                    verified += 1
                else:
                    uncertain += 1
            except Exception:
                failed += 1
        facts = dict(verified_fields=verified, failed_fields=failed, unverified_fields=uncertain)
        if fields and verified == len(fields):
            return outcome.done("browser_control", **facts)
        return outcome.unverified("browser_control", "form not fully verified; inspect before submitting", **facts)

    async def smart_click(self, description: str) -> str:
        page = await self._get_page()
        candidates = [page.get_by_role(role, name=description)
                      for role in ("button", "link", "searchbox", "textbox", "menuitem", "tab")]
        candidates.extend((page.get_by_text(description, exact=False),
                           page.get_by_placeholder(description, exact=False),
                           page.get_by_alt_text(description, exact=False),
                           page.get_by_title(description, exact=False)))
        for loc in candidates:
            try:
                if not await loc.count():
                    continue
            except Exception:
                continue
            try:
                await loc.first.click(timeout=5_000)
                return outcome.unverified("browser_control", "click delivered; application result needs inspection", clicked=True)
            except Exception:
                # A navigation timeout may happen after the click took effect.
                # Trying a second selector could pay/send/delete twice.
                return outcome.unverified("browser_control", "click result unknown; no alternate click attempted")
        return outcome.failed("browser_control", "no matching element was found")

    async def smart_type(self, description: str, text: str) -> str:
        page = await self._get_page()
        candidates = [
            ("placeholder", page.get_by_placeholder(description, exact=False)),
            ("label",       page.get_by_label(description, exact=False)),
            ("role",        page.get_by_role("textbox", name=description)),
            ("searchbox",   page.get_by_role("searchbox")),
            ("combobox",    page.get_by_role("combobox", name=description)),
        ]
        for _method, loc in candidates:
            try:
                el = loc.first
                if await el.count() == 0:
                    continue
            except Exception:
                continue
            try:
                await el.clear()
                await el.type(text, delay=50)
                return await self._typed_result(el, text)
            except Exception:
                return outcome.unverified("browser_control", "input result unknown; no alternate field attempted")
        return outcome.failed("browser_control", "no matching input was found")

    async def new_tab(self, url: str = "") -> str:
        page = await self._get_page()
        ctx  = page.context
        new  = await ctx.new_page()
        self._page = new
        if url:
            return await self.go_to(url)
        if new in ctx.pages and not new.is_closed():
            return outcome.done("browser_control", new_tab=True, verified=True)
        return outcome.unverified("browser_control", "new tab not observed after request")

    async def close_tab(self) -> str:
        page = self._page
        if page and not page.is_closed():
            ctx   = page.context
            await page.close()
            pages = ctx.pages
            self._page = pages[-1] if pages else None
            if page.is_closed():
                return outcome.done("browser_control", tab_closed=True, verified=True)
            return outcome.unverified("browser_control", "tab closure not observed")
        return outcome.failed("browser_control", "no active tab to close")

    async def screenshot(self, path: str = None) -> str:
        page = await self._get_page()
        try:
            from core import places
            save_path = path or str(places.known("desktop") / "friday_screenshot.png")
            await page.screenshot(path=save_path, full_page=False)
            if Path(save_path).is_file() and Path(save_path).stat().st_size:
                return outcome.done("browser_control", screenshot=save_path, verified=True)
            return outcome.unverified("browser_control", "screenshot file was not observed")
        except Exception as e:
            return outcome.failed("browser_control", str(e), operation="screenshot")

    async def back(self) -> str:
        page = await self._get_page()
        try:
            await page.go_back(timeout=10_000)
            return outcome.unverified("browser_control", "history request returned; inspect destination", operation="back")
        except Exception:
            return outcome.unverified("browser_control", "navigation result unknown; inspect page", operation="back")

    async def forward(self) -> str:
        page = await self._get_page()
        try:
            await page.go_forward(timeout=10_000)
            return outcome.unverified("browser_control", "history request returned; inspect destination", operation="forward")
        except Exception:
            return outcome.unverified("browser_control", "navigation result unknown; inspect page", operation="forward")

    async def reload(self) -> str:
        page = await self._get_page()
        try:
            await page.reload(timeout=15_000)
            return outcome.unverified("browser_control", "reload returned; inspect page", operation="reload")
        except Exception:
            return outcome.unverified("browser_control", "navigation result unknown; inspect page", operation="reload")

class _SessionRegistry:
    """Manages all active browser sessions."""

    def __init__(self):
        self._sessions:        dict[str, _BrowserSession] = {}
        self._active_browser:  str                        = ""
        self._lock             = threading.Lock()
        self._last_native_url: str                        = ""

    def has(self, browser_name: str | None = None) -> bool:
        """Is there an active automation session for this browser (or any)?"""
        with self._lock:
            if not browser_name:
                return bool(self._sessions)
            name = _ALIASES.get(browser_name.lower().strip(), browser_name.lower().strip())
            return name in self._sessions

    def note_native_url(self, url: str) -> None:
        self._last_native_url = url

    def pop_native_url(self) -> str:
        """Returns the last natively-opened URL once (consumed to avoid repeats)."""
        url, self._last_native_url = self._last_native_url, ""
        return url

    def _get_or_create(self, browser_name: str) -> _BrowserSession:
        with self._lock:
            if browser_name not in self._sessions:
                sess = _BrowserSession(browser_name)
                sess.start()
                self._sessions[browser_name] = sess
                print(f"[Registry] New session: {browser_name}")
            return self._sessions[browser_name]

    def get(self, browser_name: str | None = None) -> _BrowserSession:
        if not browser_name:
            browser_name = self._active_browser or _detect_default_browser()
        browser_name = _ALIASES.get(browser_name.lower().strip(), browser_name.lower().strip())
        sess = self._get_or_create(browser_name)
        self._active_browser = browser_name
        return sess

    def switch(self, browser_name: str) -> str:
        browser_name = _ALIASES.get(browser_name.lower().strip(), browser_name.lower().strip())
        self._get_or_create(browser_name)
        self._active_browser = browser_name
        return f"Active browser → {browser_name}"

    def close_one(self, browser_name: str) -> str:
        with self._lock:
            sess = self._sessions.get(browser_name)
        if sess:
            sess.close()
            with self._lock:
                if self._sessions.get(browser_name) is sess:
                    self._sessions.pop(browser_name)
            if self._active_browser == browser_name:
                self._active_browser = ""
            return outcome.done("browser_control", browser=browser_name, closed=True)
        return outcome.failed("browser_control", "no active session", browser=browser_name)

    def close_all(self) -> str:
        with self._lock:
            sessions = list(self._sessions.items())
        failures = closed = 0
        for name, session in sessions:
            try:
                session.close()
            except Exception:
                failures += 1
                continue
            closed += 1
            with self._lock:
                if self._sessions.get(name) is session:
                    self._sessions.pop(name)
                    if self._active_browser == name:
                        self._active_browser = ""
        if failures:
            return outcome.unverified("browser_control", "some browser closures could not be verified", failed_sessions=failures, closed_sessions=closed)
        return outcome.done("browser_control", closed_sessions=closed, verified=True)

    def list_sessions(self) -> str:
        with self._lock:
            if not self._sessions:
                return "No active browser sessions."
            lines = []
            for name in self._sessions:
                marker = " ◀ active" if name == self._active_browser else ""
                lines.append(f"  • {name}{marker}")
            return "Open browsers:\n" + "\n".join(lines)


_registry = _SessionRegistry()

# Every action this tool answers to. One list, used by the failure message and
# by nothing else — it exists so that being told "that is not an action" also
# tells you what the actions ARE.
_ACTIONS = (
    "go_to", "search", "new_tab", "close_tab",
    "click", "smart_click", "type", "smart_type", "fill_form", "press",
    "scroll", "get_text", "get_url", "screenshot",
    "back", "forward", "reload",
    "switch", "list_browsers", "close", "close_all",
)


def _timeout_result(action: str) -> str:
    return outcome.unverified(
        "browser_control", "deadline exceeded; cancellation requested; inspect current page before retrying",
        operation=action, cancellation_requested=True)


def _unknown_action(action: str) -> str:
    """Refuse an action this tool does not have, and say what it does have.

    THE OLD ANSWER WAS A SENTENCE, AND A SENTENCE IS NOT A FAILURE
        `f"Unknown browser action: '{action}'"` is a plain string. Nothing above
        this file could tell it apart from a success: it does not start with a
        status, so `outcome.is_problem` reads it as fine, the screen agent's
        loop counted the step as performed, and the assistant said the browser
        control function "couldn't understand the action" only because the model
        happened to read the English.

        Worse, it taught nothing. A caller told "unknown action 'open'" and
        nothing else has exactly one move available, which is to guess again.
        Observed doing precisely that: open, then "", then open.

    So this is a real failure with the valid list attached. A planner that
    reads it can correct itself on the next attempt instead of re-rolling.
    """
    return outcome.failed(
        "browser_control",
        f"there is no browser action called {action or '(empty)'!r}",
        valid_actions=", ".join(_ACTIONS))


_BRIDGE_ACTIONS = ("click", "smart_click", "type", "smart_type", "fill_form", "press", "scroll",
                   "get_text", "get_url", "screenshot", "back", "forward", "reload", "close_tab")


def _bridge_ok(browser) -> bool:
    if browser and str(browser).lower().strip() not in ("chrome", "google chrome", "google-chrome", "default", ""):
        return False
    try:
        from core import chrome_bridge
        return chrome_bridge.available()
    except Exception as e:
        print(f"[Browser] köprü yok: {e}")
        return False


def _in_own_chrome(url: str, browser) -> str:
    """In the Chrome window the owner has open, in the tab that shows the site already when there is one. '' when that cannot be done."""
    url = _normalize_url(url) if url and url.strip() else ""
    if not url.startswith(("http://", "https://")) or not _bridge_ok(browser):
        return ""
    from core import chrome_bridge
    got = chrome_bridge.show_page(url)
    if not got:
        return ""
    if not got.get("loaded"):
        return outcome.unverified("browser_control", "the page is still loading in the user's Chrome; not confirmed open", url=url)
    return outcome.done("browser_control", opened=True, reused_tab=bool(got.get("reused")), url=got.get("url") or url,
                        detail="opened in the user's own Chrome window; whether it is the right page is not checked")


def _own_chrome_only(browser) -> bool:
    if browser and str(browser).lower().strip() not in ("chrome", "google chrome", "google-chrome", "default", ""):
        return False
    try:
        from core import chrome_bridge
        return chrome_bridge.own_only()
    except Exception as e:
        print(f"[Browser] köprü ayarı okunamadı: {e}")
        return False


def _via_bridge(action: str, params: dict) -> str:
    """Do one browser step in the owner's own Chrome (active tab)."""
    from core import chrome_bridge
    b = chrome_bridge.Bridge.get()
    where = "senin Chrome'unda"
    try:
        if action in ("click", "smart_click"):
            r = b.call("click", 20, job="active", selector=params.get("selector") or "",
                       text=params.get("text") or params.get("description") or "")
            if not r.get("ok"):
                return outcome.failed("browser_control", r.get("why", "tıklanamadı"), operation=action)
            return outcome.done("browser_control", operation=action, detail=f"{where} tıklandı: {r.get('clicked', '')}")
        if action in ("type", "smart_type"):
            r = b.call("fill", 20, job="active", selector=params.get("selector") or "",
                       text=params.get("text", ""), clear=params.get("clear_first", True))
            if not r.get("ok"):
                return outcome.failed("browser_control", r.get("why", "yazılamadı"), operation=action)
            return outcome.done("browser_control", operation=action, detail=f"{where} yazıldı")
        if action == "fill_form":
            done = 0
            for sel, val in (params.get("fields") or {}).items():
                if b.call("fill", 20, job="active", selector=str(sel), text=str(val), clear=True).get("ok"):
                    done += 1
            return outcome.done("browser_control", operation=action, detail=f"{where} {done} alan dolduruldu")
        if action == "press":
            b.call("key", 15, job="active", key=params.get("key", "Enter"))
            return outcome.unverified("browser_control", "tuş gönderildi; etkisi doğrulanmadı", operation=action, detail=f"{where} {params.get('key', 'Enter')}")
        if action == "scroll":
            b.call("scroll", 15, job="active", direction=params.get("direction", "down"),
                   amount=int(params.get("amount", 500)))
            return outcome.unverified("browser_control", "kaydırma gönderildi", operation=action, detail=where)
        if action == "get_text":
            r = b.call("page_text", 30, job="active")
            return outcome.untrusted("browser", f"{r.get('title', '')} — {r.get('url', '')}\n\n{r.get('text', '')[:12000]}")
        if action == "get_url":
            r = b.call("url", 10, job="active")
            return outcome.untrusted("browser", f"{r.get('url', '')} ({r.get('title', '')})")
        if action == "screenshot":
            import base64
            import time as _t
            from pathlib import Path
            r = b.call("screenshot", 20, job="active")
            path = Path(params.get("path") or (Path.home() / "Pictures" / "FRIDAY" /
                                                  f"chrome-{_t.strftime('%Y%m%d-%H%M%S')}.png"))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(base64.b64decode(r["data"]))
            return outcome.done("browser_control", operation=action, detail=f"ekran görüntüsü: {path}")
        if action in ("back", "forward", "reload", "close_tab"):
            b.call(action, 15, job="active")
            return outcome.unverified("browser_control", "komut gönderildi", operation=action, detail=f"{where} {action}")
    except Exception as e:
        return outcome.failed("browser_control", f"Chrome köprüsü: {e}", operation=action)
    return _unknown_action(action)


def _browser_control(
    parameters:    dict = None,
    response=None,
    player=None,
    session_memory=None,
    _session=None,
) -> str:
    params  = parameters or {}
    action  = params.get("action", "").lower().strip()
    browser = params.get("browser", "").lower().strip() or None
    result  = _unknown_action(action)

    if action not in _ACTIONS:
        return _unknown_action(action)

    if action == "switch":
        target = browser or params.get("target", "").lower().strip()
        result = _registry.switch(target) if target else "Please specify a browser."
        _log(player, result)
        return result

    if action == "list_browsers":
        result = _registry.list_sessions()
        _log(player, result)
        return result

    if action == "close_all":
        result = _registry.close_all()
        _log(player, result)
        return result

    if action == "close":
        target = browser or _registry._active_browser
        result = _registry.close_one(target) if target else "No browser specified."
        _log(player, result)
        return result

    # ── Navigation is ALWAYS native ──────────────────────────────────────────
    # go_to / search / new_tab open the site in the user's own browser —
    # their own profile, logged-in accounts and start page; exactly as if the
    # user had opened it themselves. A controlled window with about:blank never
    # opens here. The only exception: if an automation flow is already running,
    # navigation continues in that window (so multi-step tasks aren't split).
    if action in ("go_to", "search", "new_tab"):
        if _registry.has(browser):
            sess = _registry.get(browser)
            try:
                if action == "search":
                    result = sess.run(sess.search(params.get("query", ""),
                                                  params.get("engine", "google")))
                elif action == "new_tab":
                    result = sess.run(sess.new_tab(params.get("url", "")))
                else:
                    result = sess.run(sess.go_to(params.get("url", "")))
            except concurrent.futures.TimeoutError:
                result = _timeout_result(action)
            except Exception as e:
                result = outcome.failed("browser_control", str(e), operation=action)
            _log(player, result)
            return result

        if action == "search":
            base    = _SEARCH_ENGINES.get(params.get("engine", "google").lower(),
                                          _SEARCH_ENGINES["google"])
            nav_url = base + quote_plus(params.get("query", ""))
        else:
            nav_url = params.get("url", "").strip()

        result = _in_own_chrome(nav_url, browser) or _open_native(nav_url, browser)
        # Remembered unless it outright FAILED. `unverified` is now the normal
        # answer for a native open - the browser does not report back - and
        # treating that as a problem would stop the automation session ever
        # resuming the page the user is actually looking at.
        if nav_url and not result.startswith(f"status={outcome.FAILED} "):
            _registry.note_native_url(_normalize_url(nav_url))
        _log(player, result)
        return result

    # ── The owner's own Chrome, through the FRIDAY Köprüsü extension ────────
    # When the extension is connected, reading and acting happen in the tab the
    # owner is looking at, with their sign-ins — not in a separate guest window.
    if _bridge_ok(browser) and action in _BRIDGE_ACTIONS:
        result = _via_bridge(action, params)
        _log(player, result)
        return result
    if action in _BRIDGE_ACTIONS and _own_chrome_only(browser):
        from core import chrome_bridge
        result = outcome.failed("browser_control", (chrome_bridge.why_not() or "Chrome köprüsü kullanılamıyor.")
                                + " Ayrı FRIDAY penceresi kullanılmıyor (yalnız senin Chrome'un).",
                                operation=action)
        _log(player, result)
        return result

    # ── Interactive actions (click/type/read…) ───────────────────────────────
    # These require a physically controllable browser; the automation window
    # only opens here, and as soon as it opens it goes to the user's last
    # navigated page — it doesn't sit on a blank page.
    try:
        sess = _session or _registry.get(browser)
    except Exception as e:
        result = outcome.failed("browser_control", str(e), operation="start")
        _log(player, result)
        return result

    try:
        last = "" if _session else _registry.pop_native_url()
        if last:
            try:
                sess.run(sess.go_to(last))
            except Exception as e:
                print(f"[Browser] Could not resume last page ({last}): {e}")

        if action == "click":
            result = sess.run(sess.click(params.get("selector"), params.get("text")))
        elif action == "type":
            result = sess.run(sess.type_text(
                params.get("selector"), params.get("text", ""), params.get("clear_first", True)))
        elif action == "scroll":
            result = sess.run(sess.scroll(params.get("direction", "down"), int(params.get("amount", 500))))
        elif action == "fill_form":
            result = sess.run(sess.fill_form(params.get("fields", {})))
        elif action == "smart_click":
            result = sess.run(sess.smart_click(params.get("description", "")))
        elif action == "smart_type":
            result = sess.run(sess.smart_type(params.get("description", ""), params.get("text", "")))
        elif action == "get_text":
            result = sess.run(sess.get_text())
        elif action == "get_url":
            result = sess.run(sess.get_url())
        elif action == "press":
            result = sess.run(sess.press(params.get("key", "Enter")))
        elif action == "close_tab":
            result = sess.run(sess.close_tab())
        elif action == "screenshot":
            result = sess.run(sess.screenshot(params.get("path")))
        elif action == "back":
            result = sess.run(sess.back())
        elif action == "forward":
            result = sess.run(sess.forward())
        elif action == "reload":
            result = sess.run(sess.reload())
        else:
            result = _unknown_action(action)

    except concurrent.futures.TimeoutError:
        result = _timeout_result(action)
    except Exception as e:
        result = outcome.failed("browser_control", str(e), operation=action)

    _log(player, result)
    return result


# Generic input can submit a payment, send a message or change an account.
# Its effect cannot be inferred safely from model-supplied selectors/flags.
_INPUT_ACTIONS = frozenset({"click", "smart_click", "type", "smart_type", "fill_form", "press"})


async def _page_snapshot(session):
    page = await session._get_page()
    content = await page.content()
    # Live input values are properties and may not appear in page.content().
    fields = await page.locator("input,textarea,select").evaluate_all(
        "els => els.map(el => [el.type, el.value, el.checked, el.selectedIndex])")
    state = json.dumps([content, fields, page.viewport_size], ensure_ascii=False)
    try:                                    # what the page says (amount, basket) — for core/action_risk
        text = (await page.inner_text("body"))[:20000]
    except Exception:                       # noqa: BLE001 — a page without a body still has an address
        text = ""
    return page, page.url, hashlib.sha256(state.encode("utf-8")).hexdigest(), text


def _request_browser_input(params, response, player, session_memory):
    from core import confirm
    request = copy.deepcopy(params)
    session = _registry.get(request.get("browser") or None)
    last = _registry.pop_native_url()
    if last:
        result = session.run(session.go_to(last))
        if outcome.is_problem(result):
            return result
    before = session.run(_page_snapshot(session))
    risk = _input_risk(request, before)
    detail = (f"Sayfa: {before[1]}\nİşlem: {json.dumps(request, ensure_ascii=False)}\n"
              f"Risk: {risk.label}{(' — ' + risk.reason) if risk.reason else ''}. "
              "Yalnızca ekrandaki hedef uygunsa onayla.")

    def execute():
        try:
            if session.run(_page_snapshot(session)) != before:
                return outcome.failed("browser_control", "page changed after consent request; nothing was executed")
            return _browser_control(request, response, player, session_memory, _session=session)
        except Exception as exc:
            return outcome.failed("browser_control", str(exc))

    return confirm.request("browser_input", "Tarayıcı etkileşimini onayla", detail, execute, risk=risk)


def _input_risk(request: dict, snapshot):
    """core/action_risk.py on a generic browser input: the target's words (selector, text, description),
    the page address, and the page's own text (an amount or a basket makes it a payment page)."""
    from core import action_risk
    page_text = str(snapshot[3]) if isinstance(snapshot, tuple) and len(snapshot) > 3 else ""
    label = " ".join(str(request.get(k) or "") for k in ("selector", "text", "description", "label", "name"))
    action = str(request.get("action") or "click").lower()
    action = {"smart_click": "click", "smart_type": "type", "fill_form": "type"}.get(action, action)
    url = str(snapshot[1]) if isinstance(snapshot, tuple) and len(snapshot) > 1 else ""
    return action_risk.classify(label, action=action, key=str(request.get("key") or ""), url=url,
                                context=page_text, field={"name": request.get("selector"), "text": request.get("description")},
                                typed=str(request.get("text") or ""))


def browser_control(parameters: dict = None, response=None, player=None, session_memory=None) -> str:
    try:
        params = parameters or {}
        action = params.get("action", "").lower().strip()
        if action in _INPUT_ACTIONS:
            return _request_browser_input(params, response, player, session_memory)
        return _browser_control(params, response, player, session_memory)
    except concurrent.futures.TimeoutError:
        return _timeout_result("browser_control")
    except Exception as exc:
        if isinstance(parameters, dict) and parameters.get("action", "").lower().strip() in ("close", "close_all"):
            return outcome.unverified("browser_control", "browser shutdown failed; actual closure needs inspection")
        return outcome.failed("browser_control", str(exc))


def _log(player, text: str):
    # ONE line, once. This printed the same string twice whenever a player was
    # attached - which is always, in the real app - and the second copy read in
    # the terminal like a second navigation. "Opened in operagx: <url>" twice in
    # a row looks exactly like the browser being opened twice, and time was
    # spent looking for a double-open that had never happened.
    print(f"[Browser] {str(text)[:80]}")


# ── Tool declaration (auto-discovered by core/action_loader.py) ──────────────
TOOL = {
    "name": "browser_control",
    "description": (
        "Generic click/type/press/form inputs require the user's matching HUD approval; model flags cannot authorize them. "
        "Controls the web browser and everything INSIDE a web page: open an "
        "address, search, click, type, scroll, read the page, manage tabs, go "
        "back and forward. Anything happening on a website is this tool - it "
        "reads the page itself, which nothing else in the assistant can do. "
        "THIS TOOL OPENS THE BROWSER ITSELF. Never call open_app for the "
        "browser first - doing both launches it twice, the second copy on a "
        "different profile with none of the user's sign-ins. 'Open Chrome and "
        "go to YouTube' is ONE call to this tool. "
        "NEVER INVENT AN ADDRESS. Only pass a url you actually know. Anything "
        "belonging to the user personally - their own channel, profile, "
        "account page, inbox or playlist - has an address you do NOT know, and "
        "guessing a path produces an error page that looks like a working one. "
        "When the exact address is not known: open the site's own address "
        "(youtube.com, instagram.com) and get to the rest with smart_click on "
        "what the page shows, or use action='search', or ask the user. A "
        "guessed path is never acceptable. "
        "TO CLICK OR TYPE ON A PAGE, PREFER action='smart_click' or "
        "action='smart_type' with a 'description' of what the thing SAYS on "
        "screen - the visible label, in the page's own language. They search "
        "the page by role, label, placeholder and text and find it. Plain "
        "'click' with a 'selector' needs a CSS selector that is exactly right "
        "for that site's markup, which is not something to guess at; use it "
        "only when the selector is known. "
        "For a job on a page that takes several steps - open a site, then find "
        "and click something on it - call 'web_agent' instead: it plans the "
        "steps, calls this tool for each of them, and checks after every one "
        "that it actually worked. "
        "Read the status it returns. 'done' means it was confirmed - for an "
        "open, the url reported back is the page's OWN address, so if it "
        "differs from what was asked for the site redirected and the user "
        "should be told. 'unverified' means the address was handed to a browser "
        "that does not report back: whether the page loaded, redirected or does "
        "not exist is unknown, so say it was opened but NOT confirmed and never "
        "that the page is up. 'failed' means nothing happened."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "go_to | search | click | type | scroll | fill_form | smart_click | smart_type | get_text | get_url | press | new_tab | close_tab | screenshot | back | forward | reload | switch | list_browsers | close | close_all"
            },
            "browser": {
                "type": "STRING",
                "description": "Target browser: chrome | edge | firefox | opera | operagx | brave | vivaldi | safari. Omit to use the currently active browser."
            },
            "url": {
                "type": "STRING",
                "description": "URL for go_to / new_tab action"
            },
            "query": {
                "type": "STRING",
                "description": "Search query for search action"
            },
            "engine": {
                "type": "STRING",
                "description": "Search engine: google | youtube | bing | duckduckgo | yandex (default: google)"
            },
            "selector": {
                "type": "STRING",
                "description": "CSS selector for click/type"
            },
            "text": {
                "type": "STRING",
                "description": "Text to click or type"
            },
            "description": {
                "type": "STRING",
                "description": "Element description for smart_click/smart_type"
            },
            "direction": {
                "type": "STRING",
                "description": "up | down for scroll"
            },
            "amount": {
                "type": "INTEGER",
                "description": "Scroll amount in pixels (default: 500)"
            },
            "key": {
                "type": "STRING",
                "description": "Key name for press action (e.g. Enter, Escape, F5)"
            },
            "path": {
                "type": "STRING",
                "description": "Save path for screenshot"
            },
            "incognito": {
                "type": "BOOLEAN",
                "description": "Open in private/incognito mode"
            },
            "clear_first": {
                "type": "BOOLEAN",
                "description": "Clear field before typing (default: true)"
            }
        },
        "required": [
            "action"
        ]
    },
    "handler": browser_control,
}
