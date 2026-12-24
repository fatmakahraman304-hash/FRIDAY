"""AR HUD: holographic pages over the live camera, turned with a wave of the hand.

Say "haberler" and the centre view becomes the camera — you, your room — with
glass news cards floating in front of it. Wave your hand to the right for the
next page, to the left for the previous one. The same view shows the weather,
the to-do list and the computer's state (plugins/ar_hud.py fills it).

    payload = {"title": "HABERLER", "subtitle": "Türkiye · 09:52",
               "pages": [[card, card, card], ...]}
    card    = {"title": str, "body": str, "meta": str, "value": str (optional, big)}

Threading: one camera thread reads frames, hands a mirrored QImage to the Qt
thread through a signal, and runs the swipe detector on the same frames, so the
camera is opened once. Without a camera the view still works on a dark
background — drag with the mouse or use ← → instead. Esc or × closes it.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import math
import threading
import time

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter,
                         QPainterPath, QPen, QRadialGradient, QTextOption)
from PyQt6.QtWidgets import QWidget

from core.turkish import upper
from gui.style import px_font
from gui.theme import C

SLIDE_S = 0.38
CAMERA_FPS = 15


class ArView(QWidget):
    frame_ready = pyqtSignal(int, object)      # generation, QImage
    swiped = pyqtSignal(int, int)              # generation, direction
    camera_state = pyqtSignal(int, str)        # generation, "" | error text
    closed = pyqtSignal()
    topic_requested = pyqtSignal(str)          # a chip was tapped: news | weather | … | room
    books_ready = pyqtSignal(int, object, str)  # scan id, books, error
    book_info = pyqtSignal(int, object)        # book index, details dict | error str
    pointer = pyqtSignal(int, object)          # generation, {"x","y","pose"} (mirrored, 0..1) | None
    hand_note = pyqtSignal(int, str)           # generation, why finger pointing is off

    CHIPS = (("news", "📰 haber"), ("weather", "🌤 hava"), ("todo", "✅ görevler"),
             ("system", "💻 sistem"), ("books", "📚 kitaplık"), ("room", "🗣 oda"))

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(False)
        self.payload: dict = {"title": "", "pages": [[]]}
        self.page = 0
        self.frame: QImage | None = None
        self.camera_note = "Kamera açılıyor…"
        self._from_page, self._dir, self._slide_t0 = 0, 0, 0.0
        self._drag_x = None
        self._gen = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.frame_ready.connect(self._on_frame)
        self.swiped.connect(self._on_swipe)
        self.camera_state.connect(self._on_camera_state)
        self._anim = QTimer(self)
        self._anim.setInterval(16)
        self._anim.timeout.connect(self._step)
        # bookshelf mode (core/bookshelf.py)
        self.mode = "cards"
        self.books: list[dict] = []
        self.scan_state, self.scan_msg = "idle", ""
        self._scan_id = 0
        self._cam_t0 = 0.0
        self._raw = None                     # last raw BGR frame (camera thread writes)
        self._ref = None                     # small grey copy of the scanned frame
        self.moved = False
        self.selected = -1
        self.info = None                     # None | "loading" | dict | str (error)
        self._book_rects: list = []
        self.books_ready.connect(self._on_books)
        self.book_info.connect(self._on_info)
        # point at a book with a finger (core/hand_pose.py, MediaPipe from Holo Masa)
        from core.hand_pose import PointSelect
        self.finger = None                   # {"x", "y", "pose"} in screen-frame terms
        self.hover, self.hold = -1, 0.0
        self._select = PointSelect()
        self.hand_msg = ""
        self._panel_rects: list = []
        self.pointer.connect(self._on_pointer)
        self.hand_note.connect(lambda g, t: g == self._gen and setattr(self, "hand_msg", t))

    # ── content ───────────────────────────────────────────────────────────
    def show_payload(self, payload: dict) -> None:
        pages = [list(p) for p in (payload.get("pages") or []) if p] or [[{
            "title": "Gösterilecek bir şey yok", "body": str(payload.get("error") or ""), "meta": ""}]]
        self.payload = dict(payload, pages=pages)
        self.page = 0
        self._dir = 0
        self.mode = "books" if payload.get("mode") == "books" else "cards"
        if self.mode == "books":
            self.books, self.selected, self.info = [], -1, None
            self.scan_state, self.scan_msg, self._ref, self.moved = "idle", "", None, False
        self.update()

    def turn(self, direction: int) -> bool:
        if self.mode == "books":
            if self.books and self.selected >= 0:          # flip through the found books
                self.select_book((self.selected + (1 if direction > 0 else -1)) % len(self.books))
            return bool(self.books)
        pages = len(self.payload.get("pages") or [])
        target = self.page + (1 if direction > 0 else -1)
        if not 0 <= target < pages:
            self._bump = time.monotonic()           # a little shake at the end
            self.update()
            return False
        self._from_page, self.page, self._dir = self.page, target, (1 if direction > 0 else -1)
        self._slide_t0 = time.monotonic()
        self.update()
        return True

    # ── camera ────────────────────────────────────────────────────────────
    def start_camera(self) -> None:
        self.stop_camera()
        self._gen += 1
        self._stop = threading.Event()
        self.camera_note = "Kamera açılıyor…"
        self._cam_t0 = time.monotonic()
        self._thread = threading.Thread(target=self._camera_loop, args=(self._gen, self._stop),
                                        daemon=True, name="friday-ar-camera")
        try:
            self._thread.start()
        except RuntimeError:
            self.camera_note = "Kamera başlatılamadı — ← → ya da sürükleyerek gez."

    def stop_camera(self) -> None:
        self._gen += 1
        self._stop.set()
        self.frame = None

    def _camera_loop(self, generation: int, stop: threading.Event) -> None:
        camera = None
        error = ""
        try:
            import cv2
            from actions.screen_processor import _cv2_backend, _get_camera_index
            from core.page_gesture import PageSwipe
            camera = cv2.VideoCapture(_get_camera_index(), _cv2_backend())
            if not camera.isOpened():
                raise RuntimeError("camera unavailable")
            detector = PageSwipe()
            self.camera_state.emit(generation, "")
            period = 1.0 / CAMERA_FPS
            tracker, tried = None, False
            from core.hand_pose import fingertip, pose
            while not stop.wait(period):
                ok, frame = camera.read()
                if not ok:
                    raise RuntimeError("no frame")
                hand_busy = False
                if self.mode == "books":
                    if not tried:
                        tried = True
                        try:
                            from core.holo_desk import HandTracker
                            tracker = HandTracker()
                        except Exception:
                            tracker = None
                            self.hand_note.emit(generation, "Parmakla seçim için Holo Masa → El takibini kur")
                    if tracker is not None:
                        try:
                            hands = tracker.detect(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB),
                                                   int(time.monotonic() * 1000))
                        except Exception:
                            hands = []
                        best = max(hands, key=lambda hnd: hnd.get("score", 0), default=None)
                        if best is not None:
                            kind = pose(best["points"])
                            tx, ty = fingertip(best["points"])
                            hand_busy = kind in ("point", "pinch")
                            self.pointer.emit(generation, {"x": 1.0 - tx, "y": ty, "pose": kind})
                        else:
                            self.pointer.emit(generation, None)
                # The detector sees the raw frame: a hand moving to the user's
                # right moves LEFT in it, which PageSwipe reports as +1 (next).
                direction = detector.feed(frame)
                if hand_busy:
                    direction = 0                   # a pointing hand is not a page swipe
                self._raw = frame
                if self._ref is not None:           # has the camera moved since the scan?
                    grey = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (64, 48))
                    self.moved = float(cv2.absdiff(grey, self._ref).mean()) > 14.0
                if direction and not stop.is_set():
                    self.swiped.emit(generation, direction)
                h, w = frame.shape[:2]
                scale = 960.0 / max(1, w)
                small = cv2.resize(frame, (int(w * scale), int(h * scale)))
                rgb = cv2.cvtColor(cv2.flip(small, 1), cv2.COLOR_BGR2RGB)   # mirror: like looking at a glass
                image = QImage(rgb.data, rgb.shape[1], rgb.shape[0], rgb.strides[0],
                               QImage.Format.Format_RGB888).copy()
                self.frame_ready.emit(generation, image)
        except Exception:
            error = "Kamera açılamadı — ← → ya da sürükleyerek gez."
        finally:
            try:
                tracker.close()
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
            if camera is not None:
                camera.release()
            if not stop.is_set():
                self.camera_state.emit(generation, error)

    def _on_frame(self, generation: int, image) -> None:
        if generation == self._gen and self.isVisible():
            self.frame = image
            if (self.mode == "books" and self.scan_state == "idle"
                    and time.monotonic() - self._cam_t0 > 0.8):
                self.start_scan()
            self.update()

    # ── bookshelf ─────────────────────────────────────────────────────────
    def start_scan(self) -> bool:
        raw = self._raw
        if raw is None:
            self.scan_state, self.scan_msg = "error", "Kitaplık taraması için kamera gerekli."
            self.update()
            return False
        try:
            import cv2
            ok, buf = cv2.imencode(".jpg", raw, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
            if not ok:
                raise ValueError("encode")
            self._ref = cv2.resize(cv2.cvtColor(raw, cv2.COLOR_BGR2GRAY), (64, 48))
        except Exception:
            self.scan_state, self.scan_msg = "error", "Kare alınamadı."
            self.update()
            return False
        self._scan_id += 1
        sid, jpeg = self._scan_id, buf.tobytes()
        self.scan_state, self.scan_msg, self.moved = "scanning", "", False
        self.books, self.selected, self.info = [], -1, None
        self._scan_t0 = time.monotonic()

        def work():
            try:
                from core import bookshelf
                self.books_ready.emit(sid, bookshelf.scan(jpeg), "")
            except Exception as exc:
                self.books_ready.emit(sid, [], str(exc) or "Tarama başarısız.")
        threading.Thread(target=work, daemon=True, name="friday-bookshelf").start()
        self.update()
        return True

    def _on_books(self, sid: int, books, error: str) -> None:
        if sid != self._scan_id:
            return
        self.books = list(books or [])
        if error:
            self.scan_state, self.scan_msg = "error", error
        else:
            self.scan_state = "done"
            self.scan_msg = (f"{len(self.books)} kitap bulundu — parmakla göster ya da dokun"
                             if self.books else "Okunabilen kitap sırtı bulunamadı — yaklaş ve tekrar tara.")
        self.update()

    def select_book(self, index: int) -> None:
        if not 0 <= index < len(self.books):
            return
        self.selected, self.info = index, "loading"
        book = self.books[index]

        def work():
            try:
                from core import bookshelf
                self.book_info.emit(index, bookshelf.details(book["title"], book.get("author", "")))
            except Exception as exc:
                self.book_info.emit(index, str(exc) or "Bilgi alınamadı.")
        threading.Thread(target=work, daemon=True, name="friday-book-info").start()
        self.update()

    def pick(self, query: str) -> bool:
        from core import bookshelf
        i = bookshelf.match(self.books, query)
        if i >= 0:
            self.select_book(i)
        return i >= 0

    def _on_info(self, index: int, info) -> None:
        if index == self.selected:
            self.info = info
            self.update()

    def _on_pointer(self, generation: int, finger) -> None:
        if generation != self._gen or self.mode != "books":
            return
        now = time.monotonic()
        self.finger = finger if isinstance(finger, dict) else None
        target = -1
        if self.finger and self.finger.get("pose") in ("point", "pinch"):
            pos = self._screen_point(self.finger["x"], self.finger["y"])
            if pos is not None and not any(r.contains(pos) for r in self._panel_rects):
                target = next((i for i, r in self._book_rects if r.contains(pos)), -1)
        if target >= 0 and self.finger.get("pose") == "pinch" and target != self.selected:
            self._select.reset()
            self.hover, self.hold = target, 1.0
            self.select_book(target)                  # a pinch is a click
            return
        if target == self.selected and target >= 0:
            self.hover, self.hold = target, 0.0       # already open
            self._select.reset()
        else:
            self.hover, self.hold, chosen = self._select.feed(target, now)
            if chosen >= 0:
                self.select_book(chosen)
        self.update()

    def _screen_point(self, x: float, y: float) -> QPointF | None:
        m = self._frame_map()
        if m is None:
            return None
        dw, dh, ox, oy = m
        return QPointF(ox + x * dw, oy + y * dh)

    def _frame_map(self):
        """(scale, ox, oy, fw, fh): how the frame sits in the widget (cover fit)."""
        img = self.frame
        if img is None or img.isNull():
            return None
        w, h = self.width(), self.height()
        scale = max(w / img.width(), h / img.height())
        dw, dh = img.width() * scale, img.height() * scale
        return dw, dh, (w - dw) / 2, (h - dh) / 2

    def _book_rect(self, box) -> QRectF | None:
        m = self._frame_map()
        if m is None:
            return None
        dw, dh, ox, oy = m
        x0, y0, x1, y1 = box
        return QRectF(ox + (1 - x1) * dw, oy + y0 * dh, (x1 - x0) * dw, (y1 - y0) * dh)   # mirrored

    def _on_swipe(self, generation: int, direction: int) -> None:
        if generation == self._gen and self.isVisible():
            self.turn(direction)

    def _on_camera_state(self, generation: int, error: str) -> None:
        if generation == self._gen:
            self.camera_note = error or "✋ Elini sağa savur: ileri · sola: geri"
            if error:
                self.frame = None
            self.update()

    # ── input ─────────────────────────────────────────────────────────────
    def showEvent(self, e):
        super().showEvent(e)
        self._anim.setInterval(33)
        self._anim.start()                         # slides, shakes and the gentle float
        self.setFocus()

    def hideEvent(self, e):
        self._anim.stop()
        self.stop_camera()
        super().hideEvent(e)

    def _close_rect(self) -> QRectF:
        return QRectF(self.width() - 58, 18, 40, 40)

    def _chip_rects(self) -> list:
        w, h = self.width(), self.height()
        cw, gap = 112.0, 8.0
        total = cw * len(self.CHIPS) + gap * (len(self.CHIPS) - 1)
        if total > w - 40:
            cw = (w - 40 - gap * (len(self.CHIPS) - 1)) / len(self.CHIPS)
            total = w - 40
        x0 = (w - total) / 2
        return [(key, label, QRectF(x0 + i * (cw + gap), h - 86, cw, 30))
                for i, (key, label) in enumerate(self.CHIPS)]

    def _banner_rect(self) -> QRectF:
        return QRectF(self.width() / 2 - 230, 84, 460, 40)

    def keyPressEvent(self, e):
        key = e.key()
        if key == Qt.Key.Key_Escape and self.mode == "books" and self.selected >= 0:
            self.selected, self.info = -1, None
            self.update()
            return
        if key in (Qt.Key.Key_Right, Qt.Key.Key_PageDown, Qt.Key.Key_Space):
            self.turn(1)
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_PageUp, Qt.Key.Key_Backspace):
            self.turn(-1)
        elif key == Qt.Key.Key_Escape:
            self.close_view()
        else:
            super().keyPressEvent(e)

    def mousePressEvent(self, e):
        pos = e.position()
        if self._close_rect().contains(pos):
            self.close_view()
            return
        for key, _label, r in self._chip_rects():
            if r.contains(pos):
                self.topic_requested.emit(key)
                return
        if self.mode == "books":
            if self.moved and self._banner_rect().contains(pos) or (
                    self.scan_state == "error" and self._banner_rect().contains(pos)):
                self.start_scan()
                return
            if self.selected >= 0:
                self.selected, self.info = -1, None       # tap anywhere: back to the shelf
                self.update()
                return
            for i, r in self._book_rects:
                if r.contains(pos):
                    self.select_book(i)
                    return
        self._drag_x = pos.x()

    def mouseReleaseEvent(self, e):
        if self._drag_x is None:
            return
        dx = e.position().x() - self._drag_x
        self._drag_x = None
        if abs(dx) > 70:
            self.turn(1 if dx < 0 else -1)          # drag the page away to the left: next

    def close_view(self) -> None:
        self.stop_camera()
        self.closed.emit()

    # ── drawing ───────────────────────────────────────────────────────────
    def _step(self):
        if self._dir and time.monotonic() - self._slide_t0 > SLIDE_S:
            self._dir = 0
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        self._background(p, w, h)
        self._chrome(p, w, h)
        self._chips(p)
        if self.mode == "books":
            self._shelf(p, w, h)
            p.end()
            return
        pages = self.payload.get("pages") or [[]]
        t = min(1.0, (time.monotonic() - self._slide_t0) / SLIDE_S) if self._dir else 1.0
        ease = 1 - (1 - t) ** 3
        bump = time.monotonic() - getattr(self, "_bump", -9)
        shake = 10 * (1 - bump / 0.4) * (1 if int(bump * 40) % 2 else -1) if bump < 0.4 else 0
        if self._dir and t < 1:
            self._cards(p, pages[self._from_page], -self._dir * w * ease, 1 - ease)
            self._cards(p, pages[self.page], self._dir * w * (1 - ease), ease)
        else:
            self._cards(p, pages[self.page], shake, 1.0)
        p.end()

    def _background(self, p: QPainter, w: int, h: int) -> None:
        if self.frame is not None and not self.frame.isNull():
            img = self.frame
            scale = max(w / img.width(), h / img.height())
            dw, dh = img.width() * scale, img.height() * scale
            p.drawImage(QRectF((w - dw) / 2, (h - dh) / 2, dw, dh), img)
            tint = QColor(C.BG)
            tint.setAlpha(105)
            p.fillRect(self.rect(), tint)
        else:
            g = QRadialGradient(QPointF(w / 2, h * 0.45), max(w, h) * 0.75)
            g.setColorAt(0, QColor(C.PANEL2))
            g.setColorAt(1, QColor(C.BG))
            p.fillRect(self.rect(), g)
        # faint holographic grid and vignette
        grid = QColor(C.PRI)
        grid.setAlpha(14)
        p.setPen(QPen(grid, 1))
        for x in range(0, w, 48):
            p.drawLine(x, 0, x, h)
        for y in range(0, h, 48):
            p.drawLine(0, y, w, y)
        v = QRadialGradient(QPointF(w / 2, h / 2), max(w, h) * 0.7)
        v.setColorAt(0.6, QColor(0, 0, 0, 0))
        v.setColorAt(1, QColor(0, 0, 0, 150))
        p.fillRect(self.rect(), v)

    def _chrome(self, p: QPainter, w: int, h: int) -> None:
        # header with a bracket
        p.setPen(QPen(QColor(C.PRI), 2))
        p.drawLine(QPointF(24, 22), QPointF(24, 68))
        p.drawLine(QPointF(24, 22), QPointF(46, 22))
        p.setFont(px_font(22, QFont.Weight.Bold, spacing=3.0))
        p.setPen(QColor(C.PRI))
        p.drawText(QRectF(38, 24, w - 200, 30), Qt.AlignmentFlag.AlignVCenter, str(self.payload.get("title", "")))
        p.setFont(px_font(12, spacing=1.2))
        p.setPen(QColor(C.TEXT_MED))
        p.drawText(QRectF(38, 52, w - 200, 18), Qt.AlignmentFlag.AlignVCenter, str(self.payload.get("subtitle", "")))
        # close ×
        r = self._close_rect()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(C.BORDER_B), 1.4))
        p.drawEllipse(r)
        p.setFont(px_font(18, QFont.Weight.Bold))
        p.setPen(QColor(C.TEXT))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, "×")
        hint = ("☝ parmakla kitabı göster, bekle: aç   ·   🤏 çimdikle: hemen aç   ·   ✋ savur: önceki · sonraki   ·   Esc geri"
                if self.mode == "books" else
                self.camera_note + "   ·   ← → · sürükle · Esc kapat")
        p.setFont(px_font(12, spacing=1.0))
        p.setPen(QColor(C.TEXT_MED))
        p.drawText(QRectF(0, h - 32, w, 22), Qt.AlignmentFlag.AlignCenter, hint)
        if self.mode == "books":
            return
        # page counter + dots
        pages = len(self.payload.get("pages") or [])
        p.setFont(px_font(13, QFont.Weight.Bold, spacing=1.5))
        p.setPen(QColor(C.ACC))
        p.drawText(QRectF(w - 160, 26, 90, 24), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                   f"{self.page + 1} / {pages}")
        dot_w = 18
        x0 = (w - dot_w * pages) / 2
        for i in range(pages):
            c = QColor(C.ACC if i == self.page else C.PRI_GHO)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(x0 + i * dot_w, h - 46, 12 if i == self.page else 8, 4), 2, 2)
        p.setBrush(Qt.BrushStyle.NoBrush)

    def _cards(self, p: QPainter, cards: list, dx: float, alpha: float) -> None:
        if not cards:
            return
        w, h = self.width(), self.height()
        n = len(cards)
        gap = 22.0
        top, bottom = 96.0, h - 100.0
        long_text = any(len(str(c.get("body") or "")) > 120 for c in cards)
        if w >= 900:
            cw = min(380.0, (w - 80 - gap * (n - 1)) / n)
            ch = min(bottom - top, 420.0 if long_text else 300.0 if any(c.get("value") for c in cards) else 250.0)
            total = cw * n + gap * (n - 1)
            rects = [QRectF((w - total) / 2 + i * (cw + gap) + dx, top + (bottom - top - ch) / 2, cw, ch)
                     for i in range(n)]
        else:                                        # narrow: stacked
            cw = w - 48
            ch = min(170.0, (bottom - top - gap * (n - 1)) / n)
            rects = [QRectF(24 + dx, top + i * (ch + gap), cw, ch) for i in range(n)]
        p.setOpacity(max(0.0, min(1.0, alpha)))
        now = time.monotonic()
        for i, (card, r) in enumerate(zip(cards, rects)):
            bob = 4.0 * __import__("math").sin(now * 1.3 + i * 1.7)      # floating, a little out of step
            self._card(p, card, r.translated(0, bob), i)
        p.setOpacity(1.0)

    def _card(self, p: QPainter, card: dict, r: QRectF, index: int) -> None:
        cut = 16.0
        path = QPainterPath()
        path.moveTo(r.left() + cut, r.top())
        path.lineTo(r.right(), r.top())
        path.lineTo(r.right(), r.bottom() - cut)
        path.lineTo(r.right() - cut, r.bottom())
        path.lineTo(r.left(), r.bottom())
        path.lineTo(r.left(), r.top() + cut)
        path.closeSubpath()
        bg = QLinearGradient(r.topLeft(), r.bottomLeft())
        a, b = QColor(C.PANEL2), QColor(C.BG)
        a.setAlpha(150)            # glass: the room shows through
        b.setAlpha(175)
        bg.setColorAt(0, a)
        bg.setColorAt(1, b)
        p.fillPath(path, bg)
        sheen = QLinearGradient(r.topLeft(), r.bottomRight())
        s0, s1 = QColor(C.PRI), QColor(C.PRI)
        s0.setAlpha(30)
        s1.setAlpha(0)
        sheen.setColorAt(0, s0)
        sheen.setColorAt(0.45, s1)
        p.fillPath(path, sheen)
        p.setBrush(Qt.BrushStyle.NoBrush)          # outlines only — never fill with a leftover brush
        glow = QColor(C.PRI)
        glow.setAlpha(80)
        p.setPen(QPen(glow, 6))
        p.drawPath(path)
        p.setPen(QPen(QColor(C.BORDER_B), 1.3))
        p.drawPath(path)
        p.fillRect(QRectF(r.left() + cut + 6, r.top() + 6, 40, 3), QColor(C.ACC))
        pad = 18.0
        y = r.top() + 20
        meta = str(card.get("meta") or "")
        if meta:
            p.setFont(px_font(11, QFont.Weight.Bold, spacing=1.4))
            p.setPen(QColor(C.ACC))
            fm = QFontMetricsF(p.font())
            p.drawText(QRectF(r.left() + pad, y, r.width() - 2 * pad, 16), Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(upper(meta), Qt.TextElideMode.ElideRight, r.width() - 2 * pad))
            y += 22
        value = str(card.get("value") or "")
        if value:
            p.setFont(px_font(44 if r.height() > 220 else 28, QFont.Weight.DemiBold))
            p.setPen(QColor(C.TEXT))
            vh = 56 if r.height() > 220 else 36
            p.drawText(QRectF(r.left() + pad, y, r.width() - 2 * pad, vh), Qt.AlignmentFlag.AlignVCenter, value)
            y += vh + 4
        title_px = 21 if r.height() > 220 else 16
        p.setFont(px_font(title_px, QFont.Weight.DemiBold))
        p.setPen(QColor(C.TEXT))
        opt = QTextOption()
        opt.setWrapMode(QTextOption.WrapMode.WordWrap)
        if card.get("title"):
            title_rect = QRectF(r.left() + pad, y, r.width() - 2 * pad, (r.bottom() - 24 - y) * (0.62 if card.get("body") else 1))
            p.drawText(title_rect, str(card.get("title") or ""), opt)
            fm = QFontMetricsF(p.font())
            used = fm.boundingRect(title_rect, int(Qt.TextFlag.TextWordWrap), str(card.get("title") or "")).height()
            y += min(used, title_rect.height()) + 10
        else:
            y += 6
        body = str(card.get("body") or "")
        if body and y < r.bottom() - 30:
            p.setFont(px_font(card.get("body_px") or 13))
            p.setPen(QColor(C.TEXT_MED))
            p.drawText(QRectF(r.left() + pad, y, r.width() - 2 * pad, r.bottom() - 20 - y), body, opt)
        # index tick
        p.setFont(px_font(10, QFont.Weight.Bold))
        p.setPen(QColor(C.TEXT_DIM))
        p.drawText(QRectF(r.right() - 60, r.bottom() - 26, 44, 16), Qt.AlignmentFlag.AlignRight,
                   f"{index + 1:02d}")

    # ── chips & bookshelf drawing ────────────────────────────────────────
    def _chips(self, p: QPainter) -> None:
        active = "books" if self.mode == "books" else str(self.payload.get("topic") or "")
        p.setFont(px_font(12, QFont.Weight.DemiBold))
        for key, label, r in self._chip_rects():
            on = key == active
            bg = QColor(C.PRI_GHO if on else C.PANEL)
            bg.setAlpha(210 if on else 150)
            p.setPen(QPen(QColor(C.PRI if on else C.BORDER_A), 1.2))
            p.setBrush(bg)
            p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
            p.setPen(QColor(C.WHITE if on else C.TEXT_MED))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, label)
        p.setBrush(Qt.BrushStyle.NoBrush)

    def _shelf(self, p: QPainter, w: int, h: int) -> None:
        now = time.monotonic()
        cyan, amber = QColor(C.PRI), QColor(C.ACC)
        self._book_rects = []
        if self.frame is None and self.scan_state == "idle":
            self._label(p, self._banner_rect(), upper(self.camera_note), amber)
        if self.scan_state == "scanning":
            # target-lock brackets sweeping in, and a scan line
            k = (now - getattr(self, "_scan_t0", now)) % 1.6 / 1.6
            m = 60 + 30 * abs(math.sin(now * 2))
            p.setPen(QPen(amber, 3))
            for (x, y, dx, dy) in ((m, 110, 1, 1), (w - m, 110, -1, 1), (m, h - 110, 1, -1), (w - m, h - 110, -1, -1)):
                p.drawLine(QPointF(x, y), QPointF(x + 50 * dx, y))
                p.drawLine(QPointF(x, y), QPointF(x, y + 50 * dy))
            sweep = QColor(C.PRI)
            sweep.setAlpha(120)
            y = 110 + (h - 220) * k
            p.setPen(QPen(sweep, 2))
            p.drawLine(QPointF(m, y), QPointF(w - m, y))
            self._label(p, QRectF(w / 2 - 200, 84, 400, 34), "HEDEF · KİLİTLENİYOR", amber)
        for i, book in enumerate(self.books):
            r = self._book_rect(book["box"])
            if r is None:
                continue
            self._book_rects.append((i, r))
            sel = i == self.selected or (i == self.hover and self.hold > 0)
            fill = QColor(C.PRI)
            fill.setAlpha(70 if sel else 28)
            p.fillRect(r, fill)
            p.setPen(QPen(amber if sel else cyan, 2.2 if sel else 1.3))
            p.drawRect(r)
            # the title along the spine
            p.save()
            vertical = r.height() > r.width() * 1.4
            p.setFont(px_font(max(9, min(17, (r.width() if vertical else r.height()) * 0.55)), QFont.Weight.Bold))
            if vertical:
                p.translate(r.center())
                p.rotate(90)
                tr = QRectF(-r.height() / 2 + 4, -r.width() / 2, r.height() - 8, r.width())
            else:
                tr = r.adjusted(4, 0, -4, 0)
            fm = QFontMetricsF(p.font())
            text = fm.elidedText(upper(book["title"]), Qt.TextElideMode.ElideRight, tr.width())
            plate = QColor(C.BG)
            plate.setAlpha(150)
            p.fillRect(QRectF(tr.left(), tr.center().y() - fm.height() / 2, fm.horizontalAdvance(text) + 6,
                              fm.height()), plate)
            p.setPen(QColor(C.WHITE if sel else C.PRI_DIM))
            p.drawText(tr.adjusted(3, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
            p.restore()
        if self.scan_state in ("done", "error") and self.selected < 0:
            if self.moved or self.scan_state == "error":
                msg = ("⚠ KAMERA KIPIRDAMIŞ · DOKUN: YENİDEN TARA" if self.moved and self.scan_state == "done"
                       else f"⚠ {upper(self.scan_msg)} · DOKUN: TEKRAR")
                self._label(p, self._banner_rect(), msg, amber, filled=True)
            else:
                self._label(p, self._banner_rect(), upper(self.scan_msg), cyan)
        self._panel_rects = []
        if self.selected >= 0:
            self._book_panels(p, w, h)
        self._finger_cursor(p)
        if self.hand_msg:
            p.setFont(px_font(11))
            p.setPen(QColor(C.ACC))
            p.drawText(QRectF(0, h - 52, w, 18), Qt.AlignmentFlag.AlignCenter, self.hand_msg)

    def _finger_cursor(self, p: QPainter) -> None:
        f = self.finger
        if not f or f.get("pose") not in ("point", "pinch"):
            return
        pos = self._screen_point(f["x"], f["y"])
        if pos is None:
            return
        amber, cyan = QColor(C.ACC), QColor(C.PRI)
        glow = QRadialGradient(pos, 22)
        g0 = QColor(cyan)
        g0.setAlpha(170)
        glow.setColorAt(0, g0)
        glow.setColorAt(1, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(pos, 22, 22)
        p.setBrush(QColor(C.WHITE))
        p.drawEllipse(pos, 4, 4)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(cyan, 1.4))
        p.drawEllipse(pos, 14, 14)
        if self.hold > 0:                            # hold-to-open ring fills up
            p.setPen(QPen(amber, 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(QRectF(pos.x() - 18, pos.y() - 18, 36, 36), 90 * 16, -int(360 * 16 * self.hold))
            if 0 <= self.hover < len(self.books):
                p.setFont(px_font(12, QFont.Weight.Bold, spacing=1.2))
                text = upper(self.books[self.hover]["title"])
                fm = QFontMetricsF(p.font())
                box = QRectF(pos.x() + 24, pos.y() - 12, fm.horizontalAdvance(text) + 18, 24)
                bg = QColor(C.BG)
                bg.setAlpha(210)
                p.setBrush(bg)
                p.setPen(QPen(amber, 1.2))
                p.drawRoundedRect(box, 12, 12)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(amber)
                p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def _label(self, p: QPainter, r: QRectF, text: str, col: QColor, filled: bool = False) -> None:
        bg = QColor(C.BG if not filled else "#2a1a05")
        bg.setAlpha(200)
        p.setBrush(bg)
        p.setPen(QPen(col, 1.4))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setFont(px_font(12, QFont.Weight.Bold, spacing=2.0))
        p.setPen(col)
        fm = QFontMetricsF(p.font())
        p.drawText(r, Qt.AlignmentFlag.AlignCenter,
                   fm.elidedText(text, Qt.TextElideMode.ElideRight, r.width() - 24))

    def _book_panels(self, p: QPainter, w: int, h: int) -> None:
        book = self.books[self.selected]
        info = self.info if isinstance(self.info, dict) else {}
        top = 140.0
        bottom = min(h - 100.0, top + 440.0)
        lw = min(300.0, w * 0.3)
        rw = min(560.0, w - lw - 80)
        x0 = (w - lw - rw - 20) / 2
        left = QRectF(x0, top, lw, bottom - top)
        right = QRectF(x0 + lw + 20, top, rw, bottom - top)
        self._panel_rects = [left, right]
        genre = info.get("genre", "").replace("i", "İ").replace("ı", "I").upper()
        meta = " · ".join(x for x in (genre, info.get("year", "")) if x)
        self._card(p, {"meta": "KİTAPLIK · KÜNYE",
                       "title": info.get("title") or book["title"],
                       "body": "\n".join(x for x in (info.get("author") or book.get("author", ""), meta,
                                                     f"{self.selected + 1:02d} / {len(self.books):02d}") if x),
                       "body_px": 15},
                   left, self.selected)
        if self.info == "loading" or self.info is None:
            body = "Kitap okunuyor…"
        elif isinstance(self.info, str):
            body = self.info
        else:
            body = info.get("summary", "")
        self._card(p, {"meta": "FRIDAY · ÖZET", "title": "", "body": body + (
            f"\n\n({info['note']})" if info.get("note") else ""), "body_px": 19}, right, self.selected + 1)
