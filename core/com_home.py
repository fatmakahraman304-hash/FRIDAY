"""Where Windows' COM objects live, so that no thread takes them with it when it ends.

WHY
    UI Automation's objects are kept for the life of FRIDAY and used from whichever thread is looking at the screen. COM ties an object to
    the "apartment" of the thread that made it. comtypes and pywinauto open one for the thread that happens to import them first, a
    single-threaded one if that thread already had it. When that thread ends, Windows may take the apartment down under the kept objects
    ("the object has disconnected", 0x80010108). Two readers also closed COM for their thread while its objects were still held, and
    released them afterwards, which COM does not allow.

WHAT THIS DOES
    ready() has one short thread import both libraries in the shared (multithreaded) apartment and tells Windows to keep that apartment for
    as long as the program runs. Every thread that has opened nothing of its own then belongs to it by itself. So: call ready() before
    touching comtypes, pywinauto or pycaw, and do NOT call CoInitialize or CoUninitialize around them.
    (Programs that are steered through their own COM interface, AutoCAD and the like, are core/com_apps.py: a thread of their own.)
"""
from __future__ import annotations

import os
import sys
import threading

from core.swallowed import note as _swallowed

_lock = threading.Lock()
_done = False


def _open() -> None:
    import ctypes
    import warnings
    try:
        cookie = ctypes.c_void_p()
        ctypes.OleDLL("ole32").CoIncrementMTAUsage(ctypes.byref(cookie))        # never given back: Windows does that when the program ends
    except (OSError, AttributeError) as exc:                   # before Windows 8
        _swallowed(exc)
    sys.coinit_flags = 0                                       # type: ignore[attr-defined]  # both libraries read this when first imported
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)           # pywinauto tells that it took the setting above
        import comtypes.client  # noqa: F401
        try:
            from pywinauto.uia_defines import IUIA
            IUIA()                                             # the object everybody shares is made here, not in a thread that ends with a window
        except Exception as exc:                               # without pywinauto the volume still works
            _swallowed(exc)


def ready() -> None:
    """Once for the whole program; afterwards it costs nothing. Elsewhere than on Windows it does nothing."""
    global _done
    if _done or os.name != "nt":
        return
    with _lock:
        if _done:
            return
        failed: list[BaseException] = []

        def work():
            try:
                _open()
            except BaseException as exc:
                failed.append(exc)
        t = threading.Thread(target=work, name="com-home", daemon=True)
        t.start()
        t.join()
        if failed:
            raise failed[0]
        _done = True
