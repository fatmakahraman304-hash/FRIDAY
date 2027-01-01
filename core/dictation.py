"""
Dictation into any program: the user speaks, the words are written where the cursor is.

While it is on FRIDAY only writes: she does not answer, and nothing said is taken as an order — "dosyayı sil" is a sentence in
a letter then. The one exception is the few phrases that steer the dictation itself. Enter is never pressed, a terminal is never
written into, and it ends by itself after a few silent minutes.
"""
from __future__ import annotations

import re
import threading
import time

from core.library import fold

SILENT_END = {"page": 180.0, "notes": 1800.0}
ENDED = {"toplanti bitti", "toplantiyi bitir", "notu bitir", "not almayi birak", "not almayi bitir"}
MARKS = (("noktalı virgül", ";"), ("iki nokta üst üste", ":"), ("soru işareti", "?"), ("ünlem işareti", "!"), ("üç nokta", "…"),
         ("yeni paragraf", "\n\n"), ("yeni satır", "\n"), ("alt satıra geç", "\n"), ("parantez aç", " ("), ("parantez kapa", ")"),
         ("tırnak aç", " “"), ("tırnak kapa", "”"), ("virgül", ","))
STOP = {"dikteyi bitir", "dikteyi durdur", "dikteyi kapat", "dikte bitti", "dikteyi birak", "yazmayi birak", "yazmayi bitir", "yazmayi durdur"}
UNDO = {"bunu sil", "son cumleyi sil", "sonuncuyu sil", "son yazdigini sil", "geri al"}
TERMINALS = ("cmd", "powershell", "pwsh", "windowsterminal", "terminal", "conhost", "putty", "wsl", "bash", "mintty")
_lock = threading.RLock()
_s = {"on": False, "armed": False, "last": 0.0, "tail": "", "count": 0, "warned": "", "mode": "page"}


def on() -> bool:
    with _lock:
        if _s["on"] and time.monotonic() - _s["last"] > SILENT_END[_s["mode"]]:
            _s["on"] = False
            print("[Dikte] sessizlik; kapandı")
        return _s["on"]


def arm(mode: str = "page") -> None:
    """Asked for: "page" writes where the cursor is, "notes" keeps meeting notes (core/meeting.py). It begins once the turn it was asked in is over, so the request itself is not written down."""
    with _lock:
        _s.update(mode=mode, armed=True, on=False, last=time.monotonic(), tail="", count=0, warned="")


def stop() -> int:
    with _lock:
        n = _s["count"]
        _s.update(on=False, armed=False)
        return n


def turn_over(spoke: bool) -> None:
    """End of a turn: an armed dictation begins when FRIDAY has said that she is ready (or a few seconds later)."""
    with _lock:
        if _s["armed"] and (spoke or time.monotonic() - _s["last"] > 6):
            _s.update(on=True, armed=False, last=time.monotonic())


def steers(text: str) -> bool:
    """One of the phrases that are an order to the dictation and not a text."""
    return " ".join(re.findall(r"[^\W_]+", fold(text))).removeprefix("friday ").strip() in STOP | UNDO | ENDED


def compose(text: str, tail: str = "") -> str:
    """Spoken punctuation made into marks, and the space or capital that what stands before asks for."""
    t = " ".join(str(text or "").split())
    for said, mark in MARKS:
        t = re.sub(rf"[\s,.]*(?<!\w){said}(?!\w)[,.]?", lambda _m, m=mark: m, t, flags=re.I)
    t = re.sub(r"[\s,.]*(?<!\w)nokta[.]?\s*(?=$|\n)", ".", t, flags=re.I)         # "nokta" is also a word: a full stop only at the end
    t = re.sub(r"[ \t]*\n[ \t]*", "\n", re.sub(r"(?<=[(“]) +| +(?=[,;:.?!…)”])", "", t))
    if not t:
        return ""
    if not tail or tail[-1] in ".?!…\n":
        i = next((i for i, c in enumerate(t) if c.isalpha()), None)
        if i is not None:
            t = t[:i] + {"i": "İ", "ı": "I"}.get(t[i], t[i].upper()) + t[i + 1:]
    if tail and tail[-1] not in "\n(“" and t[0] not in ",;:.?!…)”\n ":
        t = " " + t
    return t.lstrip(" ") if not tail or tail[-1] == "\n" else t


def _where() -> tuple[str, str, int]:
    from core.screenview import _foreground
    name, title, pid, _h = _foreground()
    return str(name), str(title), int(pid or 0)


def _refused(name: str, pid: int) -> str:
    import os
    if pid and pid == os.getpid():
        return "Yazacağım yere bir kez tıkla; şu an önde benim pencerem var."
    if any(t == name.lower().removesuffix(".exe") or (len(t) > 4 and t in name.lower()) for t in TERMINALS):
        return "Komut penceresine yazmıyorum; başka bir programa tıkla."
    return ""


def _write(text: str) -> None:
    """By the clipboard, the only way every letter arrives; what the user had copied is put back."""
    from actions import computer_control as cc
    cc._require_pyautogui()
    before = None
    if cc._require_pyperclip():
        try:
            before = cc.pyperclip.paste()
        except Exception as exc:
            print(f"[Dikte] pano okunamadı: {exc}")
    if not cc._paste_text(text):
        raise RuntimeError("pano kullanılamıyor")
    time.sleep(0.25)
    if before:
        cc.pyperclip.copy(before)


def _undo() -> None:
    from actions import computer_control as cc
    cc._require_pyautogui()
    cc.pyautogui.hotkey("command" if cc._get_os() == "mac" else "ctrl", "z")


def hear(text: str) -> str:
    """One thing the user said while dictating. Returns a line for the activity log, or ""."""
    with _lock:
        if not _s["on"]:
            return ""
        _s["last"] = time.monotonic()
        plain = " ".join(re.findall(r"[^\W_]+", fold(text))).removeprefix("friday ").strip()
        if _s["mode"] == "notes":
            if plain in ENDED:
                stop()
                return "MEETING_OVER"
            from core import meeting
            meeting.heard(text)
            _s["count"] += 1
            return ""
        if plain in STOP:
            return f"Dikte bitti; {stop()} parça yazdım."
        name, _title, pid = _where()
        why = _refused(name, pid)
        if why:
            again, _s["warned"] = _s["warned"] == why, why
            return "" if again else why + " Söylediğin yazılmadı: " + str(text)[:160]
        _s["warned"] = ""
        if plain in UNDO:
            _undo()
            _s["tail"] = _s["tail"][:-1] and " "
            return "Son yazılan geri alındı."
        out = compose(text, _s["tail"])
        if not out:
            return ""
        _write(out)
        _s["tail"], _s["count"] = (_s["tail"] + out)[-40:], _s["count"] + 1
        return ""
