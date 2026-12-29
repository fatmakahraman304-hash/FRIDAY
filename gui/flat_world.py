"""Dünya without a globe: the same layers, places and ways on the flat map, for a computer where no way of drawing the globe
holds. It takes the words the globe's page takes (web/earth/earth.js, `fridayEarth`), so gui/earth_panel.py asks both alike."""
from __future__ import annotations

import math
import time

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PyQt6.QtNetwork import QNetworkAccessManager

from gui.location_map import CityMap, tile_position
from gui.style import px_font
from gui.theme import C

EVENT = {"wildfires": "#ff6a1f", "severeStorms": "#38b6ff", "volcanoes": "#ff3355", "floods": "#2f7bff", "seaLakeIce": "#4fd0ff"}
_PLANE = QPainterPath()
_PLANE.moveTo(0, -10)
for _x, _y in ((2, -4), (10, 3), (10, 5), (2, 2.5), (1.5, 7), (4, 9), (4, 10), (0, 9), (-4, 10), (-4, 9), (-1.5, 7), (-2, 2.5), (-10, 5), (-10, 3), (-2, -4)):
    _PLANE.lineTo(_x, _y)
_PLANE.closeSubpath()


class FlatWorld(CityMap):
    def __init__(self, parent=None):
        super().__init__(QNetworkAccessManager(), parent)
        self.network.setParent(self)
        self.interactive = True
        self.show_center_marker = False
        self.zoom = 3
        self.center = tile_position(35, 33, self.zoom)
        self.rows: dict[str, list] = {}
        self.chosen = None
        self._pressed = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    # ── what the globe's page is told ──
    def call(self, what, *values):
        if what == "draw":
            self._draw(*values)
        elif what == "goTo" and values and values[0]:
            p = values[0]
            self.zoom = max(2, min(17, round(math.log2(40075000 / max(120.0, p["height"])))))
            self.set_location(p["lat"], p["lon"])

    def _draw(self, what, *values):
        if what == "show":
            self.rows[values[0]] = values[1]
        elif what == "hide":
            self.rows.pop(values[0], None)
            self.chosen = None
        elif what == "route":
            if values[0]:
                self.set_route(values[0]["points"])
            else:
                self.route_points = []
        self.update()

    def centre(self) -> dict:
        n = 2 ** self.zoom
        x, y = self.center
        return {"lat": math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n)))), "lon": (x / n * 360) % 360 - 180, "height": 40075000 / n}

    # ── the mouse ──
    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        self._pressed = event.position()

    def mouseReleaseEvent(self, event):
        if self._pressed is not None and (event.position() - self._pressed).manhattanLength() < 5:
            near = [(math.hypot(at.x() - event.position().x(), at.y() - event.position().y()), i, row) for i, (_name, row, at) in enumerate(self._places())]
            best = min(near, default=(99, 0, None))
            self.chosen = best[2] if best[0] < 16 else None
            self.update()
        self._pressed = None

    # ── drawn over the map ──
    def _places(self):
        """(layer, row, where on the screen), the ones on the screen."""
        n, cx, cy = 2 ** self.zoom, *self.center
        for name in ("events", "quakes", "planes", "found"):
            for row in self.rows.get(name) or ():
                x, y = tile_position(row["lat"], row["lon"], self.zoom)
                dx = (x - cx + n / 2) % n - n / 2                # the map goes round: the nearer of its copies
                at = QPointF(dx * 256 + self.width() / 2, (y - cy) * 256 + self.height() / 2)
                if -20 < at.x() < self.width() + 20 and -20 < at.y() < self.height() + 20:
                    yield name, row, at

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        now = time.time()
        for name, row, at in self._places():
            if name == "quakes":
                age = (now - row["when"]) / 3600
                colour = QColor("#ff2f3f" if age < 1 else "#ff7a1f" if age < 6 else "#ffc21f")
                p.setPen(QPen(colour, 2))
                fill = QColor(colour)
                fill.setAlpha(110)
                p.setBrush(fill)
                r = max(3.0, 1.5 * 1.52 ** (row["size"] - 1.2))
                p.drawEllipse(at, r, r)
            elif name == "planes":
                p.save()
                p.translate(at)
                p.rotate(row.get("heading") or 0)
                p.setPen(QPen(QColor("#2a1500"), 1))
                p.setBrush(QColor("#ffd24a"))
                p.drawPath(_PLANE)
                p.restore()
            else:
                p.setPen(QPen(QColor("#14060a"), 2))
                p.setBrush(QColor(EVENT.get(row.get("kind"), "#c07bff") if name == "events" else "#ff2f3f"))
                p.drawEllipse(at, 7, 7)
        if self.chosen:
            self._card(p, self.chosen)
        p.end()

    def _card(self, p, row):
        lines = [str(row.get("title") or ""), *map(str, row.get("lines") or ())]
        font = px_font(14)
        width = min(self.width() - 24, max(QFontMetricsF(font).horizontalAdvance(x) for x in lines) + 28)
        box = QRectF(12, 12, width, 20 * len(lines) + 18)
        back = QColor(C.PANEL)
        back.setAlpha(235)
        p.setPen(QPen(QColor(C.BORDER), 1))
        p.setBrush(back)
        p.drawRoundedRect(box, 4, 4)
        p.setFont(font)
        for i, line in enumerate(lines):
            p.setPen(QColor(C.WHITE if i == 0 else C.TEXT_MED))
            p.drawText(QRectF(26, 21 + 20 * i, width - 28, 20), Qt.AlignmentFlag.AlignVCenter, line)
