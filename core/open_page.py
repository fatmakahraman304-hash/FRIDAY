"""The one way FRIDAY opens an address, a folder or a file for the owner.

A page: in the Chrome window they already have (FRIDAY Köprüsü), else in their Chrome, and only without Chrome in whatever the
system uses. Handing it to the system first opened Edge on a computer where Edge is the default, and the owner wants none of it.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path

from core.swallowed import note as _swallowed

_QUIET = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}


def page(url: str) -> bool:
    """True when a browser took it. Up to half a minute while Chrome answers: never on the window's thread (page_soon)."""
    url = str(url or "").strip()
    if not url.lower().startswith(("http://", "https://")):
        return False
    from core import chrome_bridge, friday_chrome
    try:
        if chrome_bridge.show_page(url):
            return True
    except Exception as exc:                            # noqa: BLE001 - the next way is tried
        _swallowed(exc)
    exe = friday_chrome.chrome_exe()
    if exe:
        try:
            subprocess.Popen([exe, url], **_QUIET)      # noqa: S603 - Chrome itself, with a web address
            return True
        except OSError as exc:
            _swallowed(exc)
    import webbrowser
    try:
        return bool(webbrowser.open(url))
    except Exception as exc:                            # noqa: BLE001 - no browser at all
        _swallowed(exc)
        return False


def page_soon(url: str) -> None:
    """The same from a button of the window, which must not wait."""
    threading.Thread(target=page, args=(url,), daemon=True, name="open-page").start()


def path(what) -> bool:
    """A folder in the file manager, a file in the program the owner uses for it."""
    try:
        if sys.platform == "win32":
            os.startfile(str(what))                     # noqa: S606 - the owner's own file, in their own program
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(Path(what))], **_QUIET)      # noqa: S603, S607
        return True
    except OSError as exc:
        _swallowed(exc)
        return False
