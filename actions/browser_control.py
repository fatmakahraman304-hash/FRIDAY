
"""Pages for the owner: opening them, reading them, clicking and typing in them — always in his own Chrome.

An address goes to the Chrome window he already has (core/open_page.py when the extension is not there). Everything done INSIDE a page
goes through the FRIDAY Köprüsü extension (core/chrome_bridge.py), in the tab in front of him, with his sign-ins. There is no
automation window and no second profile: what the extension cannot do is said, with how to connect it. Another browser he names is
only opened with the address; nothing is clicked in it.
"""
from __future__ import annotations

import copy
import json
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path
from typing import Optional
from urllib.parse import quote_plus, urlsplit

from core import appidentity, outcome
from core.swallowed import note as _swallowed

_OS = platform.system()                                        # "Windows", "Darwin" or "Linux"


# ── the address ──────────────────────────────────────────────────────────────
def _normalize_url(url: str) -> str:
    """"instagram" and "instagram.com" become https://instagram.com; a full address stays. The full stop or comma of the sentence it was
    taken from is no part of it: with it a site shows an error page."""
    url = url.strip().rstrip(".,;:!?'\"")
    if not url or url.casefold() == "about:blank":
        return "about:blank"
    if "://" not in url:
        if re.match(r"[A-Za-z][A-Za-z0-9+.-]*:(?!\d+(?:/|$))", url):           # mailto:, javascript: … ("localhost:8000" is an address)
            raise ValueError("Tarayıcı yalnız HTTP ve HTTPS adreslerini açabilir.")
        url = "https://" + (url if re.search(r"[.:]", url) else f"{url}.com")
    parts = urlsplit(url)
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        raise ValueError("Tarayıcı yalnız HTTP ve HTTPS adreslerini açabilir.")
    if parts.username is not None or parts.password is not None:
        raise ValueError("Adres içinde kullanıcı adı veya parola kullanılamaz.")
    return url


_SEARCH_ENGINES = {"google": "https://www.google.com/search?q=", "youtube": "https://www.youtube.com/results?search_query=", "bing": "https://www.bing.com/search?q=",
                   "duckduckgo": "https://duckduckgo.com/?q=", "yandex": "https://yandex.com/search/?text="}


# ── the browsers of this computer ────────────────────────────────────────────
# What each is called as a program; Chrome is found by core/chrome_bridge.py. Edge is never used: asking for it means Chrome.
_BROWSER_SPECS: dict[str, dict[str, list[str]]] = {
    "Windows": {"chrome": [], "firefox": ["firefox.exe"], "opera": ["opera.exe"], "operagx": ["opera.exe"], "brave": ["brave.exe"], "vivaldi": ["vivaldi.exe"]},
    "Darwin": {"chrome": [], "firefox": ["firefox"], "opera": ["opera"], "operagx": ["opera"], "brave": ["brave browser", "brave"], "vivaldi": ["vivaldi"], "safari": []},
    "Linux": {"chrome": [], "firefox": ["firefox"], "opera": ["opera", "opera-stable"], "operagx": ["opera", "opera-stable"], "brave": ["brave-browser", "brave"],
              "vivaldi": ["vivaldi-stable", "vivaldi"]},
}
_ALIASES = {**dict.fromkeys(("google chrome", "google-chrome", "edge", "microsoft edge", "ms edge", "msedge"), "chrome"), "mozilla firefox": "firefox",
            **dict.fromkeys(("opera gx", "opera_gx"), "operagx")}
_MAC_APP_NAMES = {"chrome": "Google Chrome", "firefox": "Firefox", "opera": "Opera", "operagx": "Opera GX", "brave": "Brave Browser", "vivaldi": "Vivaldi", "safari": "Safari"}


def _in_registry(program: str, called: tuple[str, ...]) -> Optional[str]:
    """The program file as its installer has registered it with Windows."""
    import winreg
    keys = [rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{program}.exe", *(rf"SOFTWARE\Clients\StartMenuInternet\{name}\shell\open\command" for name in called)]
    for hive, key in ((hive, key) for key in keys for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER)):
        try:
            with winreg.OpenKey(hive, key) as opened:
                file = re.match(r'"?([^"]+?\.exe)', winreg.QueryValue(opened, None).strip(), re.I)
        except OSError:
            continue
        if file and Path(file[1]).exists():
            return file[1]
    return None


def _find_browser(name: str) -> Optional[str]:
    """Where this browser's program is, None when it is not on this computer."""
    if name == "chrome":
        from core import chrome_bridge
        return chrome_bridge.chrome_exe()
    programs = _BROWSER_SPECS.get(_OS, {}).get(name) or []
    found = next(filter(None, map(shutil.which, programs)), None)
    if found or _OS != "Windows" or not programs:
        return found
    opera = {"opera": ("Opera", "OperaStable"), "operagx": ("Opera GX", "OperaGXStable")}.get(name)
    if opera:                                                  # it installs itself where no path leads
        folders = [Path(root, *under, opera[0], "opera.exe") for key, under in (("LOCALAPPDATA", ("Programs",)), ("PROGRAMFILES", ()), ("PROGRAMFILES(X86)", ())) if (root := os.environ.get(key))]
        if there := next((file for file in folders if file.exists()), None):
            return str(there)
    try:
        return _in_registry(programs[0].removesuffix(".exe"), (opera[1], "opera") if opera else (name,))
    except ImportError as exc:                                 # a test that only pretends to be on Windows
        _swallowed(exc)
        return None


def _detect_default_browser() -> str:
    """The one the system opens links with; Chrome when that is Edge or cannot be known."""
    said = ""
    try:
        if _OS == "Windows":
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice") as key:
                said = winreg.QueryValueEx(key, "ProgId")[0]
        else:
            ask = ["defaults", "read", "com.apple.LaunchServices/com.apple.launchservices.secure", "LSHandlers"] if _OS == "Darwin" else ["xdg-settings", "get", "default-web-browser"]
            said = subprocess.run(ask, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5).stdout
    except (OSError, ImportError, subprocess.SubprocessError) as exc:
        _swallowed(exc)
    return next((name for name in ("firefox", "opera", "brave", "vivaldi", *(["safari"] if _OS == "Darwin" else [])) if name in said.lower()), "chrome")


def _start_browser(name: str, url: str) -> bool:
    """The program itself, as the user would start it. One built on Chromium is told to describe its pages (core/screenview.py can read
    them then); one that is running already ignores that and only takes the address."""
    if _OS == "Darwin" and (app := _MAC_APP_NAMES.get(name)):
        try:
            if subprocess.run(["open", "-a", app, *([url] if url else [])], capture_output=True, timeout=10).returncode == 0:
                return True
        except (OSError, subprocess.SubprocessError) as exc:
            _swallowed(exc)
    program = _find_browser(name)
    if not program:
        print(f"[Browser] {name} bu bilgisayarda yok")
        return False
    readable = ["--force-renderer-accessibility"] if name not in ("firefox", "safari") else []
    try:
        subprocess.Popen([program, *readable, *([url] if url else [])], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError as exc:
        print(f"[Browser] {name} başlatılamadı: {exc}")
        return False


def _open_native(url: str, browser_name: Optional[str]) -> str:
    """The address given to a browser, with the user's own profile. That the program is there can be seen; whether the page came cannot, so
    it is never called open."""
    url = _normalize_url(url or "")
    url = "" if url == "about:blank" else url
    said = (browser_name or "").lower().strip()
    name = _ALIASES.get(said, said) or ("" if url else _detect_default_browser())
    if name and _start_browser(name, url):
        running = bool(appidentity.running(name))
        if url:
            return outcome.unverified("browser_control", "the address was handed to the browser, which does not report back - whether the page actually loaded, redirected or does not "
                                      "exist is NOT known, so it must not be described as open", browser=name, url=url, browser_running=running)
        return outcome.done("browser_control", browser=name, opened=True, verified=True) if running else outcome.unverified(
            "browser_control", "the browser was launched but has not appeared in the process list yet", browser=name)
    if not url:
        return outcome.failed("browser_control", "no browser was found and no address was given to open")
    from core import open_page                                 # the owner's Chrome, else what the system uses
    if not open_page.page(url):
        return outcome.failed("browser_control", "no browser on this system could be opened", url=url)
    return outcome.unverified("browser_control", "the address was handed to the browser, which does not report back - the page is not confirmed open", url=url)


# ── inside a page ────────────────────────────────────────────────────────────
_ACTIONS = tuple("go_to search new_tab close_tab click smart_click type smart_type fill_form press scroll get_text get_url screenshot back forward reload".split())


def _unknown_action(action: str) -> str:
    """With what there is instead, so that the next try is no guess."""
    return outcome.failed("browser_control", f"there is no browser action called {action or '(empty)'!r}", valid_actions=", ".join(_ACTIONS))


def _other_browser(browser) -> str:
    """The browser he named when it is not Chrome, else ''."""
    name = str(browser or "").lower().strip()
    name = _ALIASES.get(name, name)
    return "" if name in ("chrome", "default", "") else name


def _why_not(browser) -> str:
    """Why nothing can be done inside a page now, '' when it can."""
    if _other_browser(browser):
        return "Sayfanın içinde yalnız senin Chrome'unda iş yapabiliyorum; başka tarayıcıda yalnız adres açarım."
    from core import chrome_bridge
    return chrome_bridge.ready(10)


def _in_own_chrome(url: str, browser) -> str:
    """In the Chrome window the owner has open, in the tab that shows the site already when there is one. '' when that cannot be done."""
    url = _normalize_url(url) if url and url.strip() else ""
    if not url.startswith(("http://", "https://")) or _other_browser(browser):
        return ""
    from core import chrome_bridge
    got = chrome_bridge.show_page(url)
    if not got:
        return ""
    if not got.get("loaded"):
        return outcome.unverified("browser_control", "the page is still loading in the user's Chrome; not confirmed open", url=url)
    return outcome.done("browser_control", opened=True, reused_tab=bool(got.get("reused")), url=got.get("url") or url,
                        detail="opened in the user's own Chrome window; whether it is the right page is not checked")


def _where(params: dict) -> dict:
    """What the extension finds the thing on the page by: its CSS selector, or the words that stand on it."""
    return {"selector": params.get("selector") or "", "text": params.get("description") or ""}


def _in_page(action: str, params: dict) -> str:
    """One step in the tab in front of the owner, in his own Chrome."""
    from core import chrome_bridge
    b = chrome_bridge.Bridge.get()
    where = "senin Chrome'unda"
    try:
        if action in ("click", "smart_click"):
            r = b.call("click", 20, job="active", selector=params.get("selector") or "", text=params.get("description") or params.get("text") or "")
            if not r.get("ok"):
                return outcome.failed("browser_control", r.get("why", "tıklanamadı"), operation=action)
            return outcome.unverified("browser_control", "click delivered; application result needs inspection", operation=action,
                                      detail=f"{where} tıklandı: {r.get('clicked', '')}")
        if action in ("type", "smart_type"):
            r = b.call("fill", 20, job="active", **_where(params), value=str(params.get("text") or ""), clear=params.get("clear_first", True))
            if not r.get("ok"):
                return outcome.failed("browser_control", r.get("why", "yazılamadı"), operation=action)
            if not r.get("same"):
                return outcome.unverified("browser_control", "text entry requested; final value could not be verified", operation=action, typed=True)
            return outcome.done("browser_control", operation=action, detail=f"{where} yazıldı")
        if action == "fill_form":
            fields = params.get("fields") or {}
            got = [b.call("fill", 20, job="active", selector=str(sel), value=str(val), clear=True) for sel, val in fields.items()]
            facts = {"verified_fields": sum(bool(r.get("same")) for r in got), "failed_fields": sum(not r.get("ok") for r in got)}
            if fields and facts["verified_fields"] == len(fields):
                return outcome.done("browser_control", operation=action, **facts)
            return outcome.unverified("browser_control", "form not fully verified; inspect before submitting", operation=action, **facts)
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
            r = b.call("screenshot", 20, job="active")
            from core.identity import pictures_home
            path = Path(params.get("path") or (pictures_home() /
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


def _browser_control(parameters: dict = None, response=None, player=None, session_memory=None) -> str:
    params = parameters or {}
    action, browser = (str(params.get(key) or "").lower().strip() for key in ("action", "browser"))
    if action not in _ACTIONS:
        return _unknown_action(action)
    if action in ("go_to", "search", "new_tab"):
        engine = _SEARCH_ENGINES.get(str(params.get("engine") or "").lower(), _SEARCH_ENGINES["google"])
        nav_url = engine + quote_plus(str(params.get("query") or "")) if action == "search" else str(params.get("url") or "").strip()
        result = _in_own_chrome(nav_url, browser) or _open_native(nav_url, browser)
    else:
        why = _why_not(browser)
        result = outcome.failed("browser_control", why, operation=action) if why else _in_page(action, params)
    print(f"[Browser] {str(result)[:80]}")
    return result


# Generic input can submit a payment, send a message or change an account.
# Its effect cannot be inferred safely from model-supplied selectors/flags.
_INPUT_ACTIONS = frozenset({"click", "smart_click", "type", "smart_type", "fill_form", "press"})


def _page_snapshot(request: dict):
    """(tab, address, a number for what stands in its boxes, the thing the step reaches and the amounts on it, what it says)."""
    from core import chrome_bridge
    action = str(request.get("action") or "").lower().strip()
    step = "click" if action in ("click", "smart_click") else "fill" if action in ("type", "smart_type") else ""
    what = _where(request)
    if step == "click":
        what["text"] = request.get("description") or request.get("text") or ""
    r = chrome_bridge.Bridge.get().call("look", 20, job="active", step=step, **what)
    if step and not r.get("found"):
        raise LookupError(f"sayfada bulunamadı: {what['text'] or what['selector'] or 'yazılacak alan'}")
    return r.get("tab"), str(r.get("url") or ""), r.get("state"), str(r.get("text") or "")


def _request_browser_input(params, response, player, session_memory):
    from core import confirm
    request = copy.deepcopy(params)
    why = _why_not(request.get("browser"))
    if why:
        return outcome.failed("browser_control", why, operation=str(request.get("action")))
    before = _page_snapshot(request)
    risk = _input_risk(request, before)
    detail = (f"Sayfa: {before[1]}\nİşlem: {json.dumps(request, ensure_ascii=False)}\n"
              f"Risk: {risk.label}{(' — ' + risk.reason) if risk.reason else ''}. "
              "Yalnızca ekrandaki hedef uygunsa onayla.")

    def execute():
        try:
            if _page_snapshot(request)[:3] != before[:3]:
                return outcome.failed("browser_control", "page changed after consent request; nothing was executed")
            return _browser_control(request, response, player, session_memory)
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
    except Exception as exc:
        return outcome.failed("browser_control", str(exc))


def _said(what: str, kind: str = "STRING") -> dict:
    return {"type": kind, "description": what}


TOOL = {
    "name": "browser_control",
    "description": (
        "Web pages: opening an address, searching, and everything INSIDE a page (clicking, typing, scrolling, reading, tabs, back and forward). Whatever happens on a website is this "
        "tool's; nothing else reads the page itself. It works in the user's OWN Chrome, in the tab in front of him, with his sign-ins, and has no window of its own. When it says that the "
        "FRIDAY Köprüsü extension is not connected, tell him exactly that. Clicking, typing, keys and forms wait for his yes on the screen; no argument can give it. It opens the browser "
        "ITSELF: never call open_app for it first ('Chrome'u aç, YouTube'a gir' is ONE call here). NEVER MAKE UP AN ADDRESS: pass only one you know. What is the user's own (his channel, "
        "profile, account, inbox, a playlist) has an address you do not know, and a guessed one shows an error page that looks like a real one. Then open the site itself (youtube.com) and "
        "go on with smart_click on what stands there, or search, or ask him. To click or type prefer smart_click and smart_type, with a description of what is WRITTEN on the thing, in "
        "the page's language; click with a selector only when you really know the CSS selector. A job of several steps on a page is web_agent's: it plans them, does them with this tool "
        "and looks after each. Go by the status: done was seen (the url that comes back is the page's own; if it is another than you asked for, the site has sent him on, and he should "
        "know); unverified was handed over and not seen, so say that and never that the page is there; failed did not happen."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": _said(" | ".join(_ACTIONS)),
            "browser": _said("Only for OPENING an address in another browser he names: firefox | opera | operagx | brave | vivaldi | safari. Leave it out otherwise."),
            "url": _said("go_to, new_tab: the address"),
            "query": _said("search: what to look for"),
            "engine": _said("search: google | youtube | bing | duckduckgo | yandex (google)"),
            "selector": _said("click, type: a CSS selector"),
            "text": _said("What to type, or the words to click on"),
            "description": _said("smart_click, smart_type: what is written on the thing"),
            "direction": _said("scroll: up | down"),
            "amount": _said("scroll: how many pixels (500)", "INTEGER"),
            "key": _said("press: Enter, Escape, F5 …"),
            "path": _said("screenshot: where to save it"),
            "clear_first": _said("type: empty the box first (true)", "BOOLEAN"),
        },
        "required": ["action"],
    },
    "handler": browser_control,
}
