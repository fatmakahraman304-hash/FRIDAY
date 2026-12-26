"""gui/theme.py — Palette, typography and the configuration values every part of the HUD reads.

Split out of ui.py; behaviour unchanged."""
from __future__ import annotations
from core.swallowed import note as _swallowed

import os
import platform
import re
import subprocess
import sys
from pathlib import Path


from core import look

if platform.system() == "Windows":
    _WIN_HIDE: dict = {"creationflags": subprocess.CREATE_NO_WINDOW}
else:
    _WIN_HIDE: dict = {}

# Qt's video backend prints the ffmpeg stream banner — codec, bitrate, the
# whole signed googlevideo URL — to the console for every stream it opens. That
# is two screenfuls per video, it looks like an error to anyone reading the log,
# and it puts a URL carrying the viewer's IP address into a terminal people
# paste into bug reports. Silenced here, before Qt initialises its logging.
# An explicit setting from the user is left alone.
os.environ.setdefault("QT_LOGGING_RULES", "qt.multimedia.*=false")

from PyQt6.QtGui import (
    QColor,
)
# Video playback for the HUD. Part of PyQt6, so it costs no new dependency —
# but the multimedia plugins are a separate piece of the Qt install and can be
# absent on a stripped-down system, so a failure here disables one feature
# rather than stopping FRIDAY from starting.
try:
    from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
    from PyQt6.QtMultimediaWidgets import QGraphicsVideoItem
    HAVE_VIDEO = True
except Exception as _e:            # noqa: BLE001 - reported, never fatal
    QAudioOutput = QMediaPlayer = QGraphicsVideoItem = None
    HAVE_VIDEO = False
    print(f"[Video] playback unavailable ({_e}) — the HUD will not show video.")

from PyQt6.QtWidgets import (
    QApplication,
)

try:
    from core.avatar import HoloAvatar
except Exception:      # pragma: no cover — HUD must never die over cosmetics
    HoloAvatar = None


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent

BASE_DIR   = _base_dir()
CONFIG_DIR = BASE_DIR / "config"
API_FILE   = CONFIG_DIR / "api_keys.json"


def _read_full_config() -> dict:
    """Read api_keys.json config dict. Returns {} on any error."""
    try:
        from memory.config_manager import load_api_keys
        return load_api_keys()
    except Exception:
        return {}


# Single source of truth for the release name — the window title, the header
# badge and the readme must never disagree again.
APP_VERSION  = "FRIDAY"
APP_PROTOCOL = APP_VERSION

_DEFAULT_W, _DEFAULT_H = 1760, 960
_MIN_W,     _MIN_H     = 820, 580
_LEFT_W  = 148
_RIGHT_W = 340

_OS = platform.system()  # "Windows" | "Darwin" | "Linux"


class C:
    """The window's colours. They belong to the chosen core — Kor, Fırtına or Kristal (core/look.py) — and
    change with it while the window is open (`wear_core`). Stylesheets use exactly these hex strings, which
    is what lets the change reach every panel already on screen."""
    BG = PANEL = PANEL2 = BORDER = BORDER_B = BORDER_A = PRI = PRI_DIM = PRI_GHO = ACC = ACC2 = ""
    GREEN = GREEN_D = RED = MUTED_C = TEXT = TEXT_DIM = TEXT_MED = WHITE = DARK = BAR_BG = ""


_PALETTE_KEYS = tuple(look.WINDOW[look.DEFAULT])
_core = [look.DEFAULT]


def current_palette() -> dict[str, str]:
    """A snapshot of the colours currently on class C."""
    return {k: getattr(C, k) for k in _PALETTE_KEYS}


def core_kind() -> str:
    """The core whose colours the window wears."""
    return _core[0]


def wear_core(kind: str) -> None:
    """Put this core's colours on C. Panels built afterwards use them; `retheme_all_widgets` brings the built ones along."""
    _core[0] = look.known(kind)
    for key, value in look.WINDOW[_core[0]].items():
        setattr(C, key, value)


wear_core(look.DEFAULT)


def retheme_all_widgets(old: dict[str, str], new: dict[str, str]) -> None:
    """Replace the old palette's colours with the new ones in every widget's stylesheet and repaint. Each colour is
    replaced once, so a new colour that happens to equal another old one is not changed again."""
    mapping = {old[k].lower(): new[k].lower() for k in old if old[k].lower() != new.get(k, old[k]).lower()}
    app = QApplication.instance()
    if not mapping or app is None:
        return
    find = re.compile("|".join(map(re.escape, mapping)), re.IGNORECASE)
    for w in app.allWidgets():
        try:
            ss = w.styleSheet()
            s2 = find.sub(lambda m: mapping[m.group(0).lower()], ss) if ss else ss
            if s2 != ss:
                w.setStyleSheet(s2)
            w.update()
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)


def qcol(h: str, a: int = 255) -> QColor:
    c = QColor(h); c.setAlpha(a); return c


