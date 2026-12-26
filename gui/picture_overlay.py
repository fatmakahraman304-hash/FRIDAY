"""A drawing or a picture over the whole window, to look at it closely: wheel to come closer, drag to move about,
double click for whole / true size, arrows for the next sheet, Esc or a click beside it to go back."""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QFont, QPainter, QPixmap
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from gui.style import btn_css, px_font, with_alpha
from gui.theme import C, qcol

MOST = 12.0                                   # how much closer than "whole" one can come


class PictureOverlay(QWidget):
    """The window closes it with Esc because its name ends with Overlay (gui/window.py open_things)."""

    def __init__(self, pages: list, at: int = 0, parent=None):
        super().__init__(parent)
        self.pages, self.at = list(pages), 0
        self.picture, self._small = QPixmap(), None
        self.zoom, self.middle = 1.0, QPointF(.5, .5)      # closeness, and which part of the picture is in the middle
        self._held = self._moved = None
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 16, 24, 18)
        top = QHBoxLayout()
        self.name = QLabel()
        self.name.setFont(px_font(17, QFont.Weight.Medium))
        self.name.setStyleSheet(f"color: {C.TEXT}; background: {C.DARK}; padding: 6px 12px; border-radius: 3px;")
        self.name.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        top.addWidget(self.name)
        top.addStretch(1)
        self.whole_btn = self._button("Tamamı", self.whole)
        self.close_btn = self._button("Kapat", self.close)
        top.addWidget(self.whole_btn)
        top.addWidget(self.close_btn)
        root.addLayout(top)
        root.addStretch(1)
        foot = QHBoxLayout()
        foot.addStretch(1)
        self.back_btn = self._button("Önceki", lambda: self.turn(-1))
        self.next_btn = self._button("Sonraki", lambda: self.turn(1))
        foot.addWidget(self.back_btn)
        foot.addWidget(self.next_btn)
        foot.addStretch(1)
        root.addLayout(foot)
        for b in (self.back_btn, self.next_btn):
            b.setVisible(len(self.pages) > 1)
        self.show_page(at)

    def _button(self, text, then) -> QPushButton:
        b = QPushButton(text)
        b.setStyleSheet(btn_css("dim", align="center"))
        b.setFont(px_font(14))
        b.setMinimumSize(92, 36)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda: then())
        return b

    def show_page(self, at: int) -> None:
        if not self.pages:
            return
        self.at = max(0, min(len(self.pages) - 1, at))
        source, title = self.pages[self.at]
        self.picture = source if isinstance(source, QPixmap) else QPixmap(str(source))
        self.name.setText(title + (f"   {self.at + 1} / {len(self.pages)}" if len(self.pages) > 1 else ""))
        self.back_btn.setEnabled(self.at > 0)
        self.next_btn.setEnabled(self.at < len(self.pages) - 1)
        self.whole()

    def turn(self, by: int) -> None:
        if 0 <= self.at + by < len(self.pages):
            self.show_page(self.at + by)

    # ── where the picture lies ───────────────────────────────────────────
    def _fit(self) -> float:
        if self.picture.isNull():
            return 1.0
        room = QRectF(self.rect()).adjusted(24, 64, -24, -64 if len(self.pages) > 1 else -24)
        return max(.01, min(room.width() / self.picture.width(), room.height() / self.picture.height()))

    def box(self) -> QRectF:
        """The picture on the screen."""
        k = self._fit() * self.zoom
        w, h = self.picture.width() * k, self.picture.height() * k
        c = QRectF(self.rect()).center()
        return QRectF(c.x() - w * self.middle.x(), c.y() - h * self.middle.y(), w, h)

    def _keep_in(self) -> None:
        """Never let it be pushed off the screen."""
        k = self._fit() * self.zoom
        half = QPointF(self.width() / 2 / max(1, self.picture.width() * k), self.height() / 2 / max(1, self.picture.height() * k))

        def held(v, h):
            return .5 if h >= .5 else max(h, min(1 - h, v))
        self.middle = QPointF(held(self.middle.x(), half.x()), held(self.middle.y(), half.y()))

    def whole(self) -> None:
        self.zoom, self.middle = 1.0, QPointF(.5, .5)
        self.whole_btn.setEnabled(False)
        self.update()

    def closer(self, factor: float, at: QPointF | None = None) -> None:
        """Come closer or go back, with what lies under the pointer staying under it."""
        at = QRectF(self.rect()).center() if at is None else at
        b = self.box()
        spot = QPointF((at.x() - b.x()) / max(1, b.width()), (at.y() - b.y()) / max(1, b.height()))
        self.zoom = max(1.0, min(MOST, self.zoom * factor))
        k = self._fit() * self.zoom
        c = QRectF(self.rect()).center()
        self.middle = QPointF(spot.x() - (at.x() - c.x()) / (self.picture.width() * k), spot.y() - (at.y() - c.y()) / (self.picture.height() * k))
        self._keep_in()
        self.whole_btn.setEnabled(self.zoom > 1.001)
        self.update()

    # ── hands ────────────────────────────────────────────────────────────
    def wheelEvent(self, event):
        self.closer(1.0015 ** event.angleDelta().y(), event.position())
        event.accept()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._held, self._moved = event.position(), False

    def mouseMoveEvent(self, event):
        if self._held is None:
            self.setCursor(Qt.CursorShape.OpenHandCursor if self.zoom > 1 and self.box().contains(event.position()) else Qt.CursorShape.ArrowCursor)
            return
        step = event.position() - self._held
        if not self._moved and step.manhattanLength() < 6:
            return
        self._moved, self._held = True, event.position()
        b = self.box()
        self.middle -= QPointF(step.x() / max(1, b.width()), step.y() / max(1, b.height()))
        self._keep_in()
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self.update()

    def mouseReleaseEvent(self, event):
        beside = self._held is not None and not self._moved and not self.box().contains(event.position())
        self._held = None
        if beside:
            self.close()

    def mouseDoubleClickEvent(self, event):
        if self.zoom > 1.001:
            self.whole()
        else:
            self.closer(max(2.0, 1 / self._fit()), event.position())

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key.Key_Left, Qt.Key.Key_PageUp):
            self.turn(-1)
        elif key in (Qt.Key.Key_Right, Qt.Key.Key_PageDown, Qt.Key.Key_Space):
            self.turn(1)
        elif key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.closer(1.25)
        elif key == Qt.Key.Key_Minus:
            self.closer(.8)
        elif key == Qt.Key.Key_0:
            self.whole()
        else:
            super().keyPressEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._keep_in()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.fillRect(self.rect(), with_alpha(C.DARK, .94))
        if self.picture.isNull():
            p.setPen(qcol(C.TEXT_MED))
            p.setFont(px_font(15))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Bu resim açılamadı.")
            return
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        b = self.box()
        dpr = self.devicePixelRatioF()
        w = round(b.width() * dpr)
        if w < self.picture.width():                       # smaller than it is: thin lines need a real scaling, once per size
            if self._small is None or self._small[0] != (w, self.picture.cacheKey()):
                small = self.picture.scaledToWidth(max(1, w), Qt.TransformationMode.SmoothTransformation)
                self._small = ((w, self.picture.cacheKey()), small)
            p.drawPixmap(b, self._small[1], QRectF(self._small[1].rect()))
        else:
            p.drawPixmap(b, self.picture, QRectF(self.picture.rect()))


def enlarge(owner: QWidget, pages: list, at: int = 0) -> PictureOverlay:
    """Show pages [(path or pixmap, title)] over the whole window of `owner`."""
    window = owner.window()
    room = window.centralWidget() if hasattr(window, "centralWidget") and window.centralWidget() is not None else window
    for old in room.findChildren(PictureOverlay):
        old.close()
    pages = [(p if isinstance(p, QPixmap) else Path(p), t) for p, t in pages]
    view = PictureOverlay(pages, at, room)
    view.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    view.setGeometry(room.rect())
    view.show()
    view.raise_()
    view.setFocus()
    return view
