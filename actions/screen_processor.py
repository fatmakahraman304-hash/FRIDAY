"""What FRIDAY sees when she is asked to look: the screen, or the camera. Both come back as a small JPEG ready to be sent.

Every part of the app that needs a camera opens it through `open_camera`, so the owner's phone can take the place of the computer's own.
"""
from __future__ import annotations

import io

import numpy as np
from PIL import Image

from config import get_config, get_os
from core.lazyimport import LazyModule, installed

_HAS_CV2 = installed("cv2")
cv2 = LazyModule("cv2")                          # a quarter of a second to load, and only the camera needs it

LARGEST = (1280, 720)                            # enough to read a screen by, small enough to send while talking
QUALITY = 82
DARK = 8                                         # mean brightness (of 255) under which a camera is taken for covered or not real


def _jpeg(img: Image.Image) -> tuple[bytes, str]:
    img = img if img.mode == "RGB" else img.convert("RGB")
    img.thumbnail(LARGEST, Image.Resampling.BILINEAR)
    held = io.BytesIO()
    img.save(held, "JPEG", quality=QUALITY)
    return held.getvalue(), "image/jpeg"


def _capture_screen() -> tuple[bytes, str]:
    from core import this_pc
    return _jpeg(this_pc.picture())


# ── the camera ───────────────────────────────────────────────────────────────
def _cv2_backend() -> int:
    """The way of reaching a camera that opens fastest on this system."""
    if not _HAS_CV2:
        return 0
    return getattr(cv2, {"windows": "CAP_DSHOW", "mac": "CAP_AVFOUNDATION"}.get(get_os(), "CAP_ANY"))


def open_camera(index: int | None = None, backend: int | None = None):
    """The camera every part of FRIDAY looks through: the owner's phone while it is showing something (core/phone_camera.py), else this computer's."""
    from core import phone_camera
    if phone_camera.on():
        return phone_camera.Capture()
    return cv2.VideoCapture(_get_camera_index() if index is None else index, _cv2_backend() if backend is None else backend)


def _frame(camera, settle: int):
    """One picture after `settle` thrown away (the first ones are dark or green), None when there is none. The camera is let go either way."""
    try:
        if not camera.isOpened():
            return None
        for _ in range(settle):
            camera.read()
        ok, picture = camera.read()
        return picture if ok else None
    finally:
        camera.release()


def _get_camera_index() -> int:
    """The camera that was found to work; looked for once and then remembered."""
    kept = get_config().get("camera_index")
    if kept is not None:
        return int(kept)
    found = 0
    for index in range(6) if _HAS_CV2 else ():
        picture = _frame(cv2.VideoCapture(index, _cv2_backend()), 5)
        if picture is not None and np.mean(picture) > DARK:
            found = index
            print(f"[Kamera] {index} numaralı kamera çalışıyor")
            break
    else:
        print("[Kamera] görüntü veren kamera bulunamadı; 0 numara denenecek")
    try:
        from memory.config_manager import _patch_config
        _patch_config(camera_index=found)
    except Exception as exc:                     # noqa: BLE001 - it is only looked for again next time
        print(f"[Kamera] seçim saklanamadı: {exc}")
    return found


def _capture_camera() -> tuple[bytes, str]:
    if not _HAS_CV2:
        raise RuntimeError("OpenCV (cv2) is not installed. Run: pip install opencv-python")
    camera = open_camera()
    opened = camera.isOpened()
    picture = _frame(camera, 10)
    if picture is None:
        raise RuntimeError("Camera returned no frame." if opened else "Camera could not be opened.")
    return _jpeg(Image.fromarray(cv2.cvtColor(picture, cv2.COLOR_BGR2RGB)))
