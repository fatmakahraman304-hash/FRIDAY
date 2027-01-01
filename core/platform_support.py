"""What this computer lets a program do to other programs: type and click, see the screen, bring a window to the front.

A Linux desktop under Wayland forbids all three, macOS until the user has allowed them, and neither gives an error: the key press "succeeds" and nothing happens.
So it is told beforehand, to the user when the app starts and to the model with every conversation, and nobody hears about a click that never was.
"""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from platform import system


@dataclass
class Support:
    """What is possible here; without a word to the contrary, everything."""
    os_name: str
    can_control_input: bool = True
    can_capture_screen: bool = True
    can_focus_windows: bool = True
    notes: list[str] = field(default_factory=list)          # for the user, a sentence each


def _none(name: str, why: str) -> Support:
    return Support(name, can_control_input=False, can_capture_screen=False, can_focus_windows=False, notes=[why])


def _linux_session() -> str:
    """wayland, x11, or "" with no desktop at all."""
    env = os.environ.get
    said = env("XDG_SESSION_TYPE", "").strip().lower()
    return said if said in ("wayland", "x11") else "wayland" if env("WAYLAND_DISPLAY") else "x11" if env("DISPLAY") else ""


def _linux() -> Support:
    session = _linux_session()
    if not session:
        return _none("Linux", "Bu bilgisayarda açık bir masaüstü yok: yazma, tıklama, ekranı görme ve pencere öne getirme yapılamaz. Ses, hafıza, dosyalar ve internet çalışır.")
    if session == "wayland":
        return _none("Linux", "Bu oturum Wayland: bir programın başka bir programa yazmasına, tıklamasına, ekranı görmesine ve pencere öne getirmesine izin vermez. "
                              "Giriş ekranında Xorg oturumu seçilirse bunlar da çalışır; geri kalan her şey şimdi de çalışıyor.")
    if shutil.which("xdotool") or shutil.which("wmctrl"):
        return Support("Linux")
    return Support("Linux", can_focus_windows=False, notes=["xdotool da wmctrl de kurulu değil: açık bir program öne getirilemez, yeniden açılır. Birini kurmak yeter."])


def detect() -> Support:
    """Cheap and never fails: it only reads what the system says about itself."""
    name = system()
    if name == "Darwin":                       # whether the permissions were given cannot be read, so they are only named
        return Support("macOS", notes=["macOS'ta yazıp tıklamak için Erişilebilirlik, ekranı görmek için Ekran Kaydı izni gerekir (Sistem Ayarları > Gizlilik ve Güvenlik). "
                                       "İzin verilene kadar bu işler yapılmış görünür ama hiçbir şey olmaz."])
    return Support("Windows") if name == "Windows" else _linux()


def describe_for_model(support: Support) -> list[str]:
    """Facts about the computer, with the reason, so that the model explains them instead of making a reason up."""
    out = []
    if not support.can_control_input:
        out.append("- You CANNOT type, press keys, click or move the mouse here: this system does not let one program drive another. Do not try and never say you did; tell the user why.")
    if not support.can_capture_screen:
        out.append("- You CANNOT see the screen here, for the same reason. Say so instead of describing anything.")
    if support.can_control_input and not support.can_focus_windows:
        out.append("- You cannot bring a program that is already open to the front here; opening it starts another window.")
    return out


def describe_for_user(support: Support) -> list[str]:
    return [f"SYS: {note}" for note in support.notes]
