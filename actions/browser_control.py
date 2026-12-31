
"""Pages for the owner: opening them, reading them, clicking and typing in them — always in his own Chrome.

An address goes to the Chrome window he already has (core/open_page.py when the extension is not there). Everything done INSIDE a page
goes through the FRIDAY Köprüsü extension (core/chrome_bridge.py), in the tab in front of him, with his sign-ins. There is no
automation window and no second profile: what the extension cannot do is said, with how to connect it. Another browser he names is
only opened with the address; nothing is clicked in it.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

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

# the programs a browser may be called on each system; Chrome itself is found by core/chrome_bridge.py
_BROWSER_SPECS: dict[str, dict[str, list[str]]] = {
    "Windows": {"chrome": [], "firefox": ["firefox.exe"], "opera": ["opera.exe"], "operagx": [], "brave": ["brave.exe"], "vivaldi": ["vivaldi.exe"]},
    "Darwin": {"chrome": [], "firefox": ["firefox"], "opera": ["opera"], "operagx": ["opera"], "brave": ["brave browser", "brave"], "vivaldi": ["vivaldi"], "safari": []},
    "Linux": {"chrome": [], "firefox": ["firefox"], "opera": ["opera", "opera-stable"], "operagx": ["opera", "opera-stable"], "brave": ["brave-browser", "brave"],
              "vivaldi": ["vivaldi-stable", "vivaldi"]},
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


def _find_browser(name: str) -> Optional[str]:
    """Where this browser's program is, None when it is not on this computer."""
    if name == "chrome":
        from core import chrome_bridge
        return chrome_bridge.chrome_exe()
    bins = _BROWSER_SPECS.get(_OS, {}).get(name)
    if bins is None:
        return None
    if _OS == "Windows" and name in ("opera", "operagx"):
        return _find_opera_windows()
    return next(filter(None, map(shutil.which, bins)), None) or (_find_exe_windows(name) if _OS == "Windows" else None)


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

        exe = _find_browser(name)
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

    # The owner's Chrome, else what the system uses (core/open_page.py): whichever takes it, none reports whether the page loaded.
    from core import open_page
    if open_page.page(url):
        return outcome.unverified(
            "browser_control",
            "the address was handed to the browser, which does not report back - the page is not confirmed open", url=url)
    return outcome.failed("browser_control", "no browser on this system could be opened", url=url)


# Every action this tool answers to. One list, used by the failure message and
# by nothing else — it exists so that being told "that is not an action" also
# tells you what the actions ARE.
_ACTIONS = (
    "go_to", "search", "new_tab", "close_tab",
    "click", "smart_click", "type", "smart_type", "fill_form", "press",
    "scroll", "get_text", "get_url", "screenshot",
    "back", "forward", "reload",
)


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
    params  = parameters or {}
    action  = params.get("action", "").lower().strip()
    browser = params.get("browser", "").lower().strip() or None
    if action not in _ACTIONS:
        return _unknown_action(action)
    if action in ("go_to", "search", "new_tab"):
        if action == "search":
            base    = _SEARCH_ENGINES.get(params.get("engine", "google").lower(), _SEARCH_ENGINES["google"])
            nav_url = base + quote_plus(params.get("query", ""))
        else:
            nav_url = params.get("url", "").strip()
        result = _in_own_chrome(nav_url, browser) or _open_native(nav_url, browser)
    else:
        why = _why_not(browser)
        result = outcome.failed("browser_control", why, operation=action) if why else _in_page(action, params)
    _log(player, result)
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
        "It works in the user's OWN Chrome, in the tab in front of them, with "
        "their sign-ins; it has no window of its own. When it answers that the "
        "FRIDAY Köprüsü extension is not connected, tell the user exactly that. "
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
                "description": "go_to | search | click | type | scroll | fill_form | smart_click | smart_type | get_text | get_url | press | new_tab | close_tab | screenshot | back | forward | reload"
            },
            "browser": {
                "type": "STRING",
                "description": "Only to OPEN an address in another browser the user names: firefox | opera | operagx | brave | vivaldi | safari. Omit it: everything else happens in the user's own Chrome."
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
