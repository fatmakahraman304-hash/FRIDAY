"""Bring what FRIDAY just did to the front, and show it as a HUD page.

"Chrome'u aç", "YouTube'da X'i aç", "haritada göster": the app or the page
opens — and used to stay BEHIND FRIDAY's window, so the user saw nothing
happen. After such a tool finishes successfully this module raises that
window to the front and returns what to show on the desktop overlay: a
holographic card that unfolds over the opened window like a page ("✓ AÇILDI ·
Chrome · Google"), then fades by itself.

Pure logic with injectable parts; main.py calls present() on a worker thread.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import time

BROWSER = "chrome"           # the user's browser (Edge is never used)

# tool -> how to find the window it opened
FRONT_TOOLS = {
    "open_app": lambda a: str(a.get("app_name") or a.get("name") or "").strip(),
    "browser_control": lambda a: BROWSER if str(a.get("action") or "open").lower() in (
        "open", "go_to", "goto", "navigate", "search", "new_tab", "open_url", "") else "",
    "youtube_video": lambda a: BROWSER,
    "normal_map": lambda a: BROWSER,
    "web_agent": lambda a: BROWSER,
    "blender_studio": lambda a: "blender" if str(a.get("action") or "").lower() in ("open", "start", "") else "",
}
TITLES = {
    "open_app": "AÇILDI", "browser_control": "SAYFA AÇILDI", "youtube_video": "YOUTUBE AÇILDI",
    "normal_map": "HARİTA AÇILDI", "web_agent": "SAYFA AÇILDI",
    "blender_studio": "BLENDER AÇILDI",
}
FAILED = ("error", "hata", "failed", "başarısız", "bulunamadı", "açılamadı", "not found",
          "could not", "yapamadım", "not executed", "[confirmation_pending]")


def failed(result) -> bool:
    low = str(result or "").lower()
    return not low.strip() or any(w in low for w in FAILED)


def target_for(tool: str, args: dict, result) -> str:
    pick = FRONT_TOOLS.get(tool)
    if pick is None or failed(result):
        return ""
    try:
        return pick(dict(args or {}))
    except Exception:
        return ""


def _focus(name: str) -> bool:
    from core import appidentity
    matches = appidentity.running(name)
    return bool(matches) and bool(appidentity.focus(matches[0]))


def _window_title() -> str:
    try:
        from core import screenview
        return str(screenview.look(budget_s=0.6, allow_ocr=False).title or "")
    except Exception:
        return ""


def present(tool: str, args: dict, result, *, focus=None, title=None,
            wait_s: float = 5.0, sleep=time.sleep) -> dict | None:
    """Raise the window `tool` opened; return the overlay card, or None.

    The app may still be starting, so focusing is retried for `wait_s`."""
    name = target_for(tool, args, result)
    if not name:
        return None
    focus = focus or _focus
    title = title or _window_title
    deadline = time.monotonic() + wait_s
    raised = False
    while True:
        try:
            raised = bool(focus(name))
        except Exception:
            raised = False
        if raised or time.monotonic() >= deadline:
            break
        sleep(0.4)
    if not raised:
        return None
    sleep(0.25)                                   # let the window paint before reading its title
    window = ""
    try:
        window = str(title() or "")
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    detail = str(result or "").strip().splitlines()[0][:140] if result else ""
    return {"head": TITLES.get(tool, "AÇILDI"), "app": name.title() if name.islower() else name,
            "window": window[:120], "detail": detail, "seconds": 5.0}
