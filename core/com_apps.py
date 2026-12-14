"""Talking to desktop design programs (AutoCAD, Photoshop) through Windows COM.

Each call runs on its own thread with COM initialised there, so a tool's
worker thread never inherits an apartment it did not set up, and a program
that hangs cannot freeze FRIDAY: the call gives up after `timeout` seconds.

    with_app(progid, fn, launch=True, timeout=120) -> fn(app)'s return value
    running(progid) -> True when the program is open now
"""
from __future__ import annotations

import os
import queue
import threading

WINDOWS = os.name == "nt"


class AppUnavailable(RuntimeError):
    """The program is not installed, not running (and launch=False), or not on Windows."""


def _dispatch(progid: str, launch: bool):
    import win32com.client
    try:
        return win32com.client.GetActiveObject(progid)
    except Exception:
        if not launch:
            raise AppUnavailable(f"{progid} açık değil")
    try:
        return win32com.client.Dispatch(progid)
    except Exception as exc:
        raise AppUnavailable(f"{progid} başlatılamadı (kurulu değil olabilir): {exc}") from None


def with_app(progid: str, fn, launch: bool = True, timeout: float = 120.0):
    if not WINDOWS:
        raise AppUnavailable("Bu program yalnız Windows'ta denetlenebilir")
    out: queue.Queue = queue.Queue(maxsize=1)

    def work():
        try:
            import pythoncom
        except ImportError:
            out.put((False, AppUnavailable("pywin32 kurulu değil (FRIDAY_BASLAT.cmd --install-only)")))
            return
        pythoncom.CoInitialize()
        try:
            app = _dispatch(progid, launch)
            out.put((True, fn(app)))
        except BaseException as exc:          # handed back to the caller's thread
            out.put((False, exc))
        finally:
            pythoncom.CoUninitialize()
    threading.Thread(target=work, daemon=True, name=f"com-{progid}").start()
    try:
        ok, value = out.get(timeout=timeout)
    except queue.Empty:
        raise TimeoutError(f"{progid} {timeout:.0f} saniyede yanıt vermedi (bir iletişim kutusu açık olabilir)") from None
    if ok:
        return value
    raise value


def running(progid: str) -> bool:
    if not WINDOWS:
        return False
    try:
        return bool(with_app(progid, lambda app: True, launch=False, timeout=15))
    except Exception:
        return False
