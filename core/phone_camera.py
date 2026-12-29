"""The phone as this computer's camera: pictures come over the direct line (web/eye.js → core/phone_line.py) and every part of FRIDAY that
looks through a camera sees them (actions/screen_processor.open_camera): the live view, the scan, the holo table's hands, "bak".

Only the newest picture is kept, in memory. It ends when the phone says so, when the line closes, or when nothing has come for a while."""
from __future__ import annotations

import base64
import binascii
import threading
import time

SILENT_S = 4.0                                       # no picture for this long: the phone was put away
BIG = 1_500_000
_new = threading.Condition()
_state = {"on": False, "jpeg": b"", "n": 0, "at": 0.0}


def start() -> None:
    from core.phone_line import _tani
    _tani('START')
    with _new:
        _state.update(on=True, jpeg=b"", n=0, at=time.monotonic())


def stop() -> None:
    import traceback
    from core.phone_line import _tani
    _tani(('STOP', [f.name for f in traceback.extract_stack()[-5:-1]]))
    with _new:
        _state.update(on=False, jpeg=b"")
        _new.notify_all()


def on() -> bool:
    return bool(_state["on"]) and time.monotonic() - _state["at"] < SILENT_S


def feed(picture: str | bytes) -> None:
    """One JPEG, in base64 or as it is. Anything else is dropped."""
    if not _state["on"]:
        return
    try:
        data = picture if isinstance(picture, bytes) else base64.b64decode(picture, validate=True)
    except (binascii.Error, ValueError):
        return
    if not data.startswith(b"\xff\xd8") or len(data) > BIG:
        return
    with _new:
        _state.update(jpeg=data, n=_state["n"] + 1, at=time.monotonic())
        _new.notify_all()


def latest() -> bytes:
    return _state["jpeg"] if on() else b""


class Capture:
    """Behaves like cv2.VideoCapture as far as FRIDAY uses it: read() waits for the next picture."""

    def __init__(self):
        self._seen = 0

    def isOpened(self) -> bool:                      # noqa: N802
        return on()

    def set(self, *_a) -> bool:
        return False

    def release(self) -> None:
        pass

    def read(self):
        with _new:
            _new.wait_for(lambda: _state["n"] != self._seen or not _state["on"], timeout=1.5)
            data = _state["jpeg"]
            if not data or not _state["on"]:
                return False, None
            self._seen = _state["n"]
        import cv2
        import numpy as np
        frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        return frame is not None, frame
