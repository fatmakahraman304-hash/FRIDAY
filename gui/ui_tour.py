"""ARAYÜZ TURU — every panel, page, card and window of FRIDAY opened and closed.

"Sometimes I open something and cannot close it." This walks the interface
the way the user does: each thing is opened through the same button, shortcut
or voice signal that opens it for real, then closed every way a person would
try — its own ✕/GERİ button, the button that opened it pressed again, Esc and
the home button — and after each attempt the window must be back exactly as it
was: the core in the middle, nothing left over, no stray window. A Python
error raised while opening or closing counts as a failure.

Runs on the Qt main thread (it pumps events while it waits), inside the real
window from the SİSTEM DENETİMİ and on a hidden window in the tests.
run(window) -> [{"title", "status", "detail", "fix"}].
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import os
import sys
import tempfile
import time
import traceback

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFontDatabase
from PyQt6.QtWidgets import QAbstractButton, QApplication, QLabel, QPushButton, QWidget

OK, WARN, FAIL, SKIP = "ok", "warn", "fail", "skip"
STEP = 0.35                                        # seconds to let an opening/closing settle
CLOSE_WORDS = ("✕", "×", "kapat", "geri", "← ", "core'a", "ana ekran", "close", "back", "vazgeç", "iptal")
CLOSE_KINDS = ("close", "back", "x", "cross")
M_OWN, M_AGAIN, M_ESC, M_HOME = "kendi ✕/GERİ düğmesi", "açan düğmeye tekrar basmak", "Esc", "Ana ekran düğmesi"


def pump(seconds: float = 0.25) -> None:
    app = QApplication.instance()
    end = time.monotonic() + seconds
    while True:
        app.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def _visible(widget) -> bool:
    try:
        return widget.isVisible()
    except RuntimeError:                       # deleted on the C++ side
        return False


def snapshot(w):
    """What the user sees: the page in the middle, the visible layers, the windows."""
    central = w.centralWidget()
    layers = {c for c in (central.children() if central else []) + w.children()
              if isinstance(c, QWidget) and _visible(c)}
    cards = {c for c in (getattr(w, "_left_panel", None), getattr(w, "_right_panel", None),
                         getattr(w, "_content_panel", None), getattr(w, "_quiz_panel", None))
             if c is not None and _visible(c)}
    tops = {t for t in QApplication.topLevelWidgets() if t is not w and _visible(t)
            and t.windowType() not in (Qt.WindowType.ToolTip, Qt.WindowType.Popup)}
    return w._hud_cam_stack.currentWidget(), frozenset(layers | cards), frozenset(tops)


def changes(before, after) -> list[str]:
    out = []
    if before[0] is not after[0]:
        out.append(type(after[0]).__name__)
    out += [type(x).__name__ for x in after[1] - before[1]]
    out += [type(x).__name__ + " (pencere)" for x in after[2] - before[2]]
    return out


CLOSE_TEXTS = {"✕", "×", "x", "kapat", "geri", "← geri", "geri dön", "core’a dön", "core'a dön", "ana ekran",
               "vazgeç", "iptal", "close", "back", "← core", "çık", "ana ekrana dön", "kapat ×"}


def cut_words(root) -> list[str]:
    """Buttons narrower or flatter than their words, and texts taller than the place they were given, on this screen with its own
    letters and scale: "ANA EKRAN" stood as "ANA EKRA" on a laptop. Nothing is said where there are no letters to measure with
    (an unseen window on Windows)."""
    if not QFontDatabase.families():
        return []
    out = []
    for b in root.findChildren(QPushButton):
        if b.isVisibleTo(root) and b.text().strip() and type(b).__name__ != "IconButton" and b.width() > 1:
            words = max(b.fontMetrics().horizontalAdvance(line) for line in b.text().replace("&", "").split("\n"))
            if words > b.width() - 2 or b.sizeHint().width() > b.width() + 2 and words > b.width() - 14 or b.height() < b.fontMetrics().height() - 1:
                out.append(b.text().strip().replace("\n", " ")[:40])
    for t in root.findChildren(QLabel):
        if t.isVisibleTo(root) and t.wordWrap() and t.text().strip() and t.width() > 1 and t.heightForWidth(t.width()) > t.height() + t.fontMetrics().height() // 2:
            out.append(" ".join(t.text().split())[:40])
    return list(dict.fromkeys(out))


def _fold(text: str) -> str:
    return " ".join(str(text or "").replace("&", "").translate({ord("İ"): "i", ord("I"): "ı"}).casefold().split())


DESTRUCTIVE = ("sil", "unut", "kaldır", "delete", "remove", "forget", "temizle", "çöp", "trash")


def _close_score(b) -> int:
    """How surely a button closes what opened. A button that deletes, forgets or removes is never pressed,
    whatever it looks like — a row's ✕ in the memory panel once deleted a memory entry."""
    kind = str(getattr(b, "_kind", "")).lower()
    raw = _fold(b.text())
    text = raw.strip("‹◂←✕×▸→ ")
    hint = _fold(" ".join((b.toolTip(), b.accessibleName(), b.objectName())))
    if b.property("destructive") or any(word in hint.split() or word in text.split() for word in DESTRUCTIVE):
        return 0
    if kind in CLOSE_KINDS:
        return 4
    if text in CLOSE_TEXTS and text not in ("", "x"):
        return 3                                     # a word: KAPAT, GERİ … beats a bare ✕
    if raw in ("✕", "×", "x"):
        return 2
    if any(word in hint for word in ("kapat", "geri dön", "core'a", "core’a", "close", "back")):
        return 1
    return 0


def own_close_button(w, before):
    """The ✕ / GERİ of whatever opened: searched only inside what is new on screen."""
    after = snapshot(w)
    roots = [x for x in after[1] - before[1]] + [x for x in after[2] - before[2]]
    if after[0] is not before[0]:
        roots.insert(0, after[0])
    best, score = None, 0
    for root in roots:
        for b in root.findChildren(QAbstractButton):
            if not _visible(b) or not b.isEnabled():
                continue
            sc = _close_score(b)
            if sc > score:
                best, score = b, sc
    if best is None:
        for root in roots:                         # painted ✕ (AR HUD, debate room)
            rect = getattr(root, "_close_rect", None)
            if callable(rect):
                return _PaintedClose(root, rect())
    return best


class _PaintedClose:
    """A ✕ drawn on a widget rather than a button: clicked where it is drawn."""

    def __init__(self, widget, rect):
        self.widget, self.rect = widget, rect

    def click(self):
        from PyQt6.QtTest import QTest
        c = self.rect.center()
        QTest.mouseClick(self.widget, Qt.MouseButton.LeftButton, pos=c.toPoint())


ESC_NOTES: list = []          # what the tour had to do about Esc while FRIDAY was speaking


def _speaking(w) -> bool:
    return getattr(w, "_conversation_state", "") == "SPEAKING"


def _press_escape(w, before):
    """Esc as a person presses it. While FRIDAY speaks, Esc first silences her (by design) — the audit's own
    voice test made her speak during the tour, so every panel looked as if Esc could not close it
    (21.12.2026, 19 warnings). The tour waits for her to finish; if she is still talking, it presses twice."""
    after = snapshot(w)
    new_windows = [t for t in after[2] - before[2]]
    target = new_windows[0] if new_windows else w
    for _ in range(40):                                  # up to ~8 s for the sentence to end
        if not _speaking(w):
            break
        pump(0.2)
    if _speaking(w) and target is w:
        _type(target, "Escape")                         # 1st: stop speaking
        pump(0.15)
        ESC_NOTES.append("FRIDAY konuşuyordu: ilk Esc susturdu, ikinci Esc kapattı")
    _type(target, "Escape")


def _in_front(widget) -> bool:
    """Bring a window to the front and say whether it really got there: Windows refuses while the owner types elsewhere."""
    for _ in range(4):
        if QApplication.activeWindow() is widget:
            return True
        widget.activateWindow()
        widget.raise_()
        pump(0.05)
    return QApplication.activeWindow() is widget


def _type(widget, sequence: str) -> None:
    """A shortcut as a person types it. Qt delivers shortcuts only to the window in front; with the owner busy in another
    program every shortcut looked cut off (23.12.2026: 3 errors and 11 warnings for keys that worked). Then the
    shortcut that is bound to these keys is set off itself: one that is not there, or switched off, still fails."""
    from PyQt6.QtGui import QKeySequence, QShortcut
    from PyQt6.QtTest import QTest
    keys = QKeySequence(sequence)
    if not _in_front(widget):
        bound = [s for s in widget.findChildren(QShortcut) if s.key() == keys and s.isEnabled()]
        if len(bound) == 1:
            bound[0].activated.emit()
            return
    QTest.keyClick(widget, keys[0].key(), keys[0].keyboardModifiers())


def reset(w, base) -> None:
    """Back to the starting state whatever happened (so one failure does not spoil the next)."""
    try:
        w.close_all()
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    pump(0.15)
    for t in snapshot(w)[2] - base[2]:
        try:
            t.close()
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
    pump(0.1)


class _Errors:
    """Python errors raised in Qt slots while one entry is tried."""

    def __enter__(self):
        self.items, self._hook = [], sys.excepthook
        sys.excepthook = lambda t, v, tb: self.items.append("".join(traceback.format_exception_only(t, v)).strip())
        return self

    def __exit__(self, *exc):
        sys.excepthook = self._hook
        return False


# ── what can be opened ───────────────────────────────────────────────────────
def _png() -> str:
    from PyQt6.QtGui import QColor, QImage
    path = os.path.join(tempfile.gettempdir(), "friday-arayuz-turu.png")
    if not os.path.exists(path):
        img = QImage(64, 48, QImage.Format.Format_RGB32)
        img.fill(QColor(20, 140, 220))
        img.save(path)
    return path


def entries(w, include_audit: bool = True):
    """[(title, open, rail_button or None, expect_esc)] — rail first, then voice and settings openers."""
    out = []
    for button, tip in getattr(w, "_rose_nav", []):
        out.append((tip, button.click, button, True))
    for button in getattr(w, "_nav_extras", []):
        if button is getattr(w, "_audit_btn", None) and not include_audit:
            continue
        out.append((button.toolTip().split(" — ")[0] or type(button).__name__, button.click, button, True))
    sig = lambda name, *args: (lambda: getattr(w, name).emit(*args))
    out += [
        ("Sesli komut: içerik paneli", sig("_content_sig", "ARAYÜZ TURU — deneme", "Deneme içeriği"), None, True),
        ("Sesli komut: soru paneli", sig("_quiz_sig", "Deneme", [{"question": "2 + 2 kaç?", "options": ["3", "4"],
                                                                  "answer": "4"}], None), None, True),
        ("Sesli komut: belge incelemesi", sig("_review_sig", "Deneme incelemesi", "Kısa özet",
                                             [{"severity": "info", "title": "Not", "detail": "Deneme"}], []), None, True),
        ("Sesli komut: resim gösterme", lambda: w._image_open_sig.emit(_png(), "Deneme resmi"), None, True),
        ("Sesli komut: AR HUD", sig("_ar_sig", {"pages": [[{"title": "Deneme", "body": "Kart", "meta": ""}]],
                                                "camera": False}), None, True),
        ("Tartışma odası penceresi", lambda: _debate_window(w), None, True),
        ("Onay şeridi (Esc = İptal)", sig("_confirm_sig", "Arayüz turu onayı", "Deneme — onaylanmaz", "ui-tour"),
         None, True),
        ("Pano paneli", sig("_clipboard_sig", "FRIDAY arayüz turu panosu"), None, True),
        ("Düşünce stüdyosu (Ctrl+Shift+M)", lambda: _keys(w, "Ctrl+Shift+M"), None, True),
        ("Dünya haritası (Ctrl+Shift+O)", lambda: _keys(w, "Ctrl+Shift+O"), None, True),
        ("Holo Masa (Ctrl+Shift+H)", lambda: _keys(w, "Ctrl+Shift+H"), None, True),
        ("Sesli komut: Kontrol Merkezi", sig("_control_center_sig", True), None, True),
        ("Sesli komut: satranç", sig("_chess_sig", True), None, True),
        ("Sesli komut: Dünya haritası", sig("_world_map_sig", True), None, True),
        ("Sesli komut: Holo Masa", sig("_holo_desk_sig", {"params": {"mode": "open"}}), None, True),
        ("Ayarlar: hafıza", w._open_memory_panel, None, True),
        ("Ayarlar: Hafıza sayfası", lambda: _settings_category(w, "Hafıza"), None, True),
        ("Ayarlar: ses cihazları", w._open_audio_devices, None, True),
        ("Ayarlar: eklentiler", w._open_plugin_manager, None, True),
        ("Ayarlar: eklenti ayarları", w._open_plugin_settings, None, True),
        ("Ayarlar: motor ve sağlayıcılar", w._open_providers, None, True),
        ("Ayarlar: sistem kartı", lambda: w._set_card_open(w._left_panel, True), None, True),
    ]
    return out


def _settings_category(w, name):
    """Settings opened on one of its pages (Hafıza: everything FRIDAY saved)."""
    w._open_settings_page()
    page = getattr(w, "_settings_page", None)
    if page is not None and hasattr(page, "show_category"):
        page.show_category(name)


def _debate_window(w):
    """The debate room's window alone: opening it through the voice command would start the models talking."""
    view = w._debate_view()
    view.setGeometry(w.centralWidget().rect())
    view.show()
    view.raise_()


def _keys(w, sequence: str):
    pump(0.1)
    _type(w, sequence)


# ── the tour ─────────────────────────────────────────────────────────────────
def try_entry(w, base, title, opener, button, expect_esc=True):
    methods = [M_OWN] + ([M_AGAIN] if button is not None else []) + ([M_ESC] if expect_esc else []) + [M_HOME]
    results, opened_as, errors, notes, tight = {}, "", [], [], []
    for method in methods:
        reset(w, base)
        with _Errors() as caught:
            modal = {}

            def watch():
                m = QApplication.activeModalWidget()
                if m is None or modal:
                    return
                timer.stop()
                from PyQt6.QtTest import QTest
                modal["w"] = m
                QTest.keyClick(m, Qt.Key.Key_Escape)          # what a person does first
                QTimer.singleShot(400, lambda: _unstick(m))

            def _unstick(m):
                if _visible(m):
                    modal["stuck"] = True
                    m.reject() if hasattr(m, "reject") else m.close()
            timer = QTimer()                                 # a modal window would block the tour: looked for until it is there
            timer.timeout.connect(watch)                     # (one look after 0.7 s missed a slow one: the audit stood still 109 s)
            timer.start(500)
            try:
                opener()
            except Exception as exc:
                caught.items.append(f"{type(exc).__name__}: {exc}")
            pump(STEP)
            timer.stop()
            if modal:
                pump(0.5)
                errors += caught.items
                name = type(modal["w"]).__name__
                if modal.get("stuck"):
                    return {"title": title, "status": FAIL,
                            "detail": f"{name} ayrı pencere olarak açıldı ama Esc ile kapanmadı (tur Vazgeç ile kapattı)",
                            "fix": "Pencerenin köşesindeki ✕ ile kapat; ekran görüntüsünü gönder."}
                return {"title": title, "status": FAIL if errors else OK,
                        "detail": f"{name} ayrı pencere olarak açıldı ve Esc ile kapandı"
                                  + (f" · Python hatası: {errors[0][:160]}" if errors else ""), "fix": ""}
            before_close = snapshot(w)
            opened = changes(base, before_close)
            if not opened:
                errors += caught.items
                return {"title": title, "status": FAIL, "detail": "Açılmadı: ekranda hiçbir şey değişmedi"
                        + (f" · hata: {caught.items[0][:160]}" if caught.items else ""),
                        "fix": "Bu düğmenin/komutun bağlantısı kopuk; ekran görüntüsünü gönder."}
            if not opened_as and (tight := cut_words(w)):
                pump(0.4)                                      # not while it is still growing to its size
                tight = [t for t in cut_words(w) if t in tight]
            opened_as = opened_as or ", ".join(dict.fromkeys(opened))
            try:
                if method == M_OWN:
                    target = own_close_button(w, base)
                    if target is None:
                        results[method] = None
                        notes.append("kendi kapatma düğmesi bulunamadı")
                        errors += caught.items
                        continue
                    target.click()
                elif method == M_AGAIN:
                    button.click()
                elif method == M_ESC:
                    _press_escape(w, base)
                else:
                    w._rose_home_btn.click()
            except Exception as exc:
                caught.items.append(f"{type(exc).__name__}: {exc}")
            pump(STEP)
            left = changes(base, snapshot(w))
            results[method] = not left
            if left:
                notes.append(f"{method} sonrası açık kaldı: {', '.join(dict.fromkeys(left))}")
        errors += caught.items
    reset(w, base)
    tried = {m: r for m, r in results.items() if r is not None}
    failed = [m for m, r in tried.items() if not r]
    marks = " · ".join(f"{m} {'✔' if r else '✖' if r is not None else '—'}" for m, r in results.items())
    detail = f"Açıldı ({opened_as}) · kapatma: {marks}"
    if errors:
        detail += f" · Python hatası: {errors[0][:160]}"
    if notes:
        detail += " · " + "; ".join(notes[:3])
    if errors or (tried and len(failed) == len(tried)):
        status = FAIL
    elif failed or results.get(M_OWN) is None:
        status = WARN
    else:
        status = WARN if tight else OK
    if tight:
        detail += " · sığmayan yazı: " + ", ".join(f"“{t}”" for t in tight[:4])
    fix = "Pencereyi büyütünce okunur; ekran görüntüsünü gönder." if tight else ""
    if failed:
        fix = "Şimdilik açık kalırsa Ana ekran düğmesi (ev simgesi) her şeyi kapatır. Ekran görüntüsünü gönder; düzeltilecek."
    return {"title": title, "status": status, "detail": detail, "fix": fix}


def run(w, include_audit: bool = True, progress=None) -> list[dict]:
    """Open and close everything; the window is left as it was found."""
    start_page = w._hud_cam_stack.currentWidget()
    w.close_all()
    pump(0.2)
    base = snapshot(w)
    rows = []
    for title, opener, button, expect_esc in entries(w, include_audit):
        try:
            row = try_entry(w, base, title, opener, button, expect_esc)
        except Exception as exc:
            row = {"title": title, "status": FAIL, "detail": f"Tur bu adımda durdu: {type(exc).__name__}: {exc}",
                   "fix": ""}
            reset(w, base)
        rows.append(row)
        if progress:
            progress(row)
    if start_page is not None and start_page is not w.hud:
        w._hud_cam_stack.setCurrentWidget(start_page)
    return rows
