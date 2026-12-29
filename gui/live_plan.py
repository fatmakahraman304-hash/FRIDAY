"""The window in which a plan is drawn before the user's eyes: axes, walls, doors, stairs, letters, dimensions, line by line on white paper.
What is drawn comes from core/live_plan.py. When it is finished the sheet stays; "Yeniden çiz" draws it once more."""
from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QPixmap, QPolygonF
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from gui.style import btn_css, px_font
from gui.theme import C

PAPER = QColor("#ffffff")
TICK_MS = 33
SHARE = {"Akslar": 0.6, "Kolonlar": 0.5, "Duvarlar": 3.0, "Kapı ve pencereler": 2.2, "Merdiven": 1.2, "Mobilya": 1.4, "Taramalar": 0.6, "Yazılar": 1.0, "Ölçüler": 1.6}


class Sheet(QWidget):
    """The paper. Strokes are painted onto a picture once and never again, so a big plan costs no more than a small one."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.plan: dict | None = None
        self.done = 0                                      # strokes that stand
        self.flat: list = []
        self.pic = QPixmap()
        self.setMinimumSize(420, 320)

    def begin(self, plan: dict) -> None:
        self.plan, self.done = plan, 0
        self.flat = [s for _w, row in plan["steps"] for s in row]
        self._fresh()

    def _fresh(self) -> None:
        dpr = self.devicePixelRatioF()
        self.pic = QPixmap(max(1, int(self.width() * dpr)), max(1, int(self.height() * dpr)))
        self.pic.setDevicePixelRatio(dpr)
        self.pic.fill(PAPER)
        if self.plan:
            x0, y0, x1, y1 = self.plan["bounds"]
            self.k = min((self.width() - 36) / max(0.1, x1 - x0), (self.height() - 36) / max(0.1, y1 - y0))
            self.ox = (self.width() - (x1 - x0) * self.k) / 2 - x0 * self.k
            self.oy = (self.height() + (y1 - y0) * self.k) / 2 + y0 * self.k
            self._paint(0, self.done)
        self.update()

    def go(self, upto: int) -> None:
        upto = min(len(self.flat), upto)
        if upto > self.done:
            self._paint(self.done, upto)
            self.done = upto
            self.update()

    def _at(self, p) -> QPointF:
        return QPointF(self.ox + p[0] * self.k, self.oy - p[1] * self.k)

    def _paint(self, a: int, b: int) -> None:
        if b <= a:
            return
        p = QPainter(self.pic)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for kind, rgb, pen, v in self.flat[a:b]:
            ink = QColor(*rgb)
            p.setPen(QPen(ink, max(0.7, pen * self.k * 0.045)))
            p.setBrush(Qt.BrushStyle.NoBrush)
            if kind == "line":
                p.drawLine(self._at(v[0]), self._at(v[1]))
            elif kind == "poly":
                pts, closed, filled = v
                q = QPolygonF([self._at(t) for t in pts])
                if filled:
                    p.setBrush(QBrush(ink))
                (p.drawPolygon if closed or filled else p.drawPolyline)(q)
            elif kind in ("arc", "circle"):
                c, r = self._at(v[0]), v[1] * self.k
                box = QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)
                if kind == "arc":
                    p.drawArc(box, int(v[2] * 16), int((v[3] - v[2]) * 16))
                else:
                    if v[2]:
                        p.setBrush(QBrush(ink))
                    p.drawEllipse(box)
            elif kind == "text":
                at, words, high, align, turned = v
                size = high * self.k * 1.18
                if size < 3.5:                             # it could not be read at this size
                    continue
                f = QFont(px_font(max(4, round(size))))
                p.setFont(f)
                w = p.fontMetrics().horizontalAdvance(words)
                p.save()
                p.translate(self._at(at))
                p.rotate(-turned)
                x = {"left": 0.0, "center": -w / 2, "right": -w}.get(align, -w / 2)
                p.drawText(QRectF(x, -size, w + 4, 2 * size), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, words)
                p.restore()
        p.end()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fresh()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.drawPixmap(0, 0, self.pic)
        if self.plan and 0 < self.done < len(self.flat):       # the point of the pen
            kind, _rgb, _pen, v = self.flat[self.done - 1]
            at = self._at(v[1] if kind == "line" else v[0][-1] if kind == "poly" else v[0])
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(C.PRI))
            p.drawEllipse(at, 5, 5)


class LivePlan(QWidget):
    """play(plans) draws one sheet after another. on_done() is called once when the last one stands, not when he closes it before."""

    def __init__(self, seconds: float = 14.0):
        super().__init__(None, Qt.WindowType.Window)
        self.seconds, self.on_done = seconds, lambda: None
        self.setWindowTitle("FRIDAY çiziyor")
        self.setStyleSheet(f"QWidget {{ background: {C.BG}; }} QLabel {{ color: {C.TEXT}; background: transparent; }}")
        whole = QVBoxLayout(self)
        whole.setContentsMargins(16, 12, 16, 14)
        whole.setSpacing(10)
        head = QHBoxLayout()
        self.title, self.now = QLabel(""), QLabel("")
        self.title.setFont(px_font(20, QFont.Weight.Light))
        self.now.setFont(px_font(14))
        self.now.setStyleSheet(f"color: {C.PRI};")
        head.addWidget(self.title)
        head.addSpacing(14)
        head.addWidget(self.now, 1)
        self.once = self._button("Yeniden çiz", self.again)
        self.skip = self._button("Bitmişini göster", self.finish)
        for b in (self.once, self.skip, self._button("Kapat", self.close)):
            head.addWidget(b)
        whole.addLayout(head)
        self.sheet = Sheet()
        whole.addWidget(self.sheet, 1)
        self.plans: list[dict] = []
        self.at, self.marks, self.part, self.told = 0, [], 0.0, True
        self.timer = QTimer(self)
        self.timer.setInterval(TICK_MS)
        self.timer.timeout.connect(self._tick)

    def _button(self, text: str, then) -> QPushButton:
        b = QPushButton(text)
        b.setFont(px_font(13))
        b.setStyleSheet(btn_css())
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda _=False: then())
        return b

    def play(self, plans: list[dict]) -> None:
        self.plans = [p for p in plans if p.get("steps")]
        if not self.plans:
            return
        if not self.isVisible():
            screen = QApplication.primaryScreen()
            if screen is not None:
                g = screen.availableGeometry()
                self.setGeometry(g.x() + int(g.width() * .12), g.y() + int(g.height() * .07), int(g.width() * .76), int(g.height() * .84))
            self.show()
        self.raise_()
        self.told = False
        self._page(0)

    def _page(self, at: int) -> None:
        self.at, plan = at, self.plans[at]
        self.title.setText(plan["title"])
        self.sheet.begin(plan)
        total = sum(SHARE.get(w, 1.0) for w, _r in plan["steps"])
        self.marks, n, t = [], 0, 0.0                      # (words, first stroke, last stroke, begins, ends) in seconds
        for w, row in plan["steps"]:
            long = self.seconds * SHARE.get(w, 1.0) / total
            self.marks.append((w, n, n + len(row), t, t + long))
            n, t = n + len(row), t + long
        self.part = 0.0
        self.skip.setEnabled(True)
        self.timer.start()

    def _tick(self) -> None:
        self.part += TICK_MS / 1000
        mark = next((m for m in self.marks if self.part < m[4]), None)
        if mark is None:
            self.sheet.go(len(self.sheet.flat))
            if self.part > self.marks[-1][4] + 1.2 and self.at + 1 < len(self.plans):
                self._page(self.at + 1)
            elif self.at + 1 >= len(self.plans):
                self._stands()
            return
        words, a, b, begins, ends = mark
        self.now.setText(words)
        self.sheet.go(a + math.ceil((b - a) * (self.part - begins) / max(0.01, ends - begins)))

    def _stands(self) -> None:
        self.timer.stop()
        self.now.setText("Bitti")
        self.skip.setEnabled(False)
        if not self.told:
            self.told = True
            self.on_done()

    def finish(self) -> None:
        self.at = len(self.plans) - 1
        self.sheet.begin(self.plans[self.at])
        self.sheet.go(len(self.sheet.flat))
        self._stands()

    def again(self) -> None:
        if self.plans:
            self._page(0)

    def closeEvent(self, event):
        self.timer.stop()
        super().closeEvent(event)
