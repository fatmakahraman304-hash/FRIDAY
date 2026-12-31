"""What every part of the window needs to know: its colours, its sizes, the system it runs on, and what of Qt is there."""
from __future__ import annotations

import os
import platform
import re

# Qt writes the whole address of every film it opens to the console, with this computer's own address in it. Said before Qt is loaded, unless the user said otherwise.
os.environ.setdefault("QT_LOGGING_RULES", "qt.multimedia.*=false")

from PyQt6.QtGui import QColor  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from core import look  # noqa: E402
from core.swallowed import note as _swallowed  # noqa: E402
from memory.config_manager import CONFIG_DIR, load_api_keys  # noqa: E402, F401

try:                                             # a part of Qt that a lean installation leaves out: without it there is no film in the window, and everything else
    from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
    from PyQt6.QtMultimediaWidgets import QGraphicsVideoItem
except Exception as _missing:                    # noqa: BLE001
    QAudioOutput = QMediaPlayer = QGraphicsVideoItem = None
    print(f"[Pencere] film gösterilemeyecek: {_missing}")
HAVE_VIDEO = QMediaPlayer is not None

try:
    from core.avatar import HoloAvatar
except Exception as _missing:                    # noqa: BLE001 - her face is an ornament
    HoloAvatar = None
    print(f"[Pencere] yüz çizilemeyecek: {_missing}")

APP_PROTOCOL = "FRIDAY"
_DEFAULT_W, _DEFAULT_H = 1760, 960
_MIN_W, _MIN_H = 820, 580
_OS = platform.system()                          # Windows, Darwin or Linux


def _read_full_config() -> dict:
    """The settings, {} when they cannot be read: the window opens all the same."""
    try:
        return load_api_keys()
    except Exception as exc:                     # noqa: BLE001
        _swallowed(exc)
        return {}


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
    """Bring what is already on the screen along: the old core's colours in every stylesheet become the new one's. All in one pass, or a new colour that is also an
    old one would be changed twice."""
    turns = {old[name].lower(): new.get(name, old[name]).lower() for name in old}
    turns = {was: now for was, now in turns.items() if was != now}
    app = QApplication.instance()
    if app is None or not turns:
        return
    find = re.compile("|".join(map(re.escape, turns)), re.IGNORECASE)
    for widget in app.allWidgets():
        try:
            css = widget.styleSheet()
            changed = find.sub(lambda hit: turns[hit[0].lower()], css)
            if changed != css:
                widget.setStyleSheet(changed)
            widget.update()
        except RuntimeError as exc:              # taken down in the meantime
            _swallowed(exc)


def qcol(colour: str, alpha: int = 255) -> QColor:
    out = QColor(colour)
    out.setAlpha(alpha)
    return out
