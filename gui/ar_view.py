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

import threading
import time

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter,
                         QPainterPath, QPen, QRadialGradient, QTextOption)
from PyQt6.QtWidgets import QWidget

from gui.style import px_font
from gui.theme import C

SLIDE_S = 0.38
CAMERA_FPS = 15


class ArView(QWidget):
    frame_ready = pyqtSignal(int, object)      # generation, QImage
    swiped = pyqtSignal(int, int)              # generation, direction
    camera_state = pyqtSignal(int, str)        # generation, "" | error text
    closed = pyqtSignal()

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

    # ── content ───────────────────────────────────────────────────────────
    def show_payload(self, payload: dict) -> None:
        pages = [list(p) for p in (payload.get("pages") or []) if p] or [[{
            "title": "Gösterilecek bir şey yok", "body": str(payload.get("error") or ""), "meta": ""}]]
        self.payload = dict(payload, pages=pages)
        self.page = 0
        self._dir = 0
        self.update()

    def turn(self, direction: int) -> bool:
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
            while not stop.wait(period):
                ok, frame = camera.read()
                if not ok:
                    raise RuntimeError("no frame")
                # The detector sees the raw frame: a hand moving to the user's
                # right moves LEFT in it, which PageSwipe reports as +1 (next).
                direction = detector.feed(frame)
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
            if camera is not None:
                camera.release()
            if not stop.is_set():
                self.camera_state.emit(generation, error)

    def _on_frame(self, generation: int, image) -> None:
        if generation == self._gen and self.isVisible():
            self.frame = image
            self.update()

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

    def keyPressEvent(self, e):
        key = e.key()
        if key in (Qt.Key.Key_Right, Qt.Key.Key_PageDown, Qt.Key.Key_Space):
            self.turn(1)
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_PageUp, Qt.Key.Key_Backspace):
            self.turn(-1)
        elif key == Qt.Key.Key_Escape:
            self.close_view()
        else:
            super().keyPressEvent(e)

    def mousePressEvent(self, e):
        if self._close_rect().contains(e.position()):
            self.close_view()
            return
        self._drag_x = e.position().x()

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
            p.drawRoundedRect(QRectF(x0 + i * dot_w, h - 44, 12 if i == self.page else 8, 4), 2, 2)
        p.setBrush(Qt.BrushStyle.NoBrush)
        # hint
        p.setFont(px_font(12, spacing=1.0))
        p.setPen(QColor(C.TEXT_MED))
        p.drawText(QRectF(0, h - 32, w, 22), Qt.AlignmentFlag.AlignCenter,
                   (self.camera_note + "   ·   ← → · sürükle · Esc kapat"))

    def _cards(self, p: QPainter, cards: list, dx: float, alpha: float) -> None:
        if not cards:
            return
        w, h = self.width(), self.height()
        n = len(cards)
        gap = 22.0
        top, bottom = 96.0, h - 64.0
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
                       fm.elidedText(meta.upper(), Qt.TextElideMode.ElideRight, r.width() - 2 * pad))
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
        title_rect = QRectF(r.left() + pad, y, r.width() - 2 * pad, (r.bottom() - 24 - y) * (0.62 if card.get("body") else 1))
        p.drawText(title_rect, str(card.get("title") or ""), opt)
        fm = QFontMetricsF(p.font())
        used = fm.boundingRect(title_rect, int(Qt.TextFlag.TextWordWrap), str(card.get("title") or "")).height()
        y += min(used, title_rect.height()) + 10
        body = str(card.get("body") or "")
        if body and y < r.bottom() - 30:
            p.setFont(px_font(13))
            p.setPen(QColor(C.TEXT_MED))
            p.drawText(QRectF(r.left() + pad, y, r.width() - 2 * pad, r.bottom() - 20 - y), body, opt)
        # index tick
        p.setFont(px_font(10, QFont.Weight.Bold))
        p.setPen(QColor(C.TEXT_DIM))
        p.drawText(QRectF(r.right() - 60, r.bottom() - 26, 44, 16), Qt.AlignmentFlag.AlignRight,
                   f"{index + 1:02d}")
