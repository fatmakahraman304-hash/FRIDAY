"""Dünya: a real globe with earthquakes, aircraft, nature's events and the way between two places on it.

The page is isolated: no Python bridge, no credentials, no camera, and only its own files, the map pictures and the globe's
engine may load. What is drawn on it is fetched here (core/world_live.py) and handed over as plain rows."""
from __future__ import annotations

import json
import math
import threading
import time

from PyQt6.QtCore import Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QComboBox, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit

from core.swallowed import note as _swallowed
from gui.globe_page import EARTH_ROOT, allowed_resource  # noqa: F401 - what the page may load; asked for here by the trials
from gui.style import btn_css, px_font
from gui.theme import C

# layer: (its button, what it shows, seconds between two looks, the word for its number)
LAYERS = {"quakes": ("Depremler", "Son 24 saatin depremleri: ne kadar büyükse daire o kadar büyük, son bir saattekiler kırmızı", 300, "deprem (24 saat)"),
          "planes": ("Uçaklar", "Şu an havada olan uçaklar; üstüne tıklayınca uçuşu, yüksekliği ve hızı görünür", 10, "uçak"),
          "events": ("Yangın ve fırtına", "Süren orman yangınları, fırtınalar, yanardağlar ve seller (NASA)", 1800, "doğa olayı"),
          "found": ("Yakındakiler", "Sesle son aranan yerler: “Mağusa'da eczane”, “yakınımdaki nalbur”", 3600, "yer")}
FAR_UP = 3_000_000          # metres: above this the aircraft of the whole Earth are shown, and asked for seldom
OPENING, REOPENING = "Dünya açılıyor…", "Dünya başka bir yolla yeniden açılıyor…"
NO_GLOBE = "3D dünya için PyQt6-WebEngine gerekiyor. Her şey düz haritada gösteriliyor."
NOT_HERE = "3D dünya bu bilgisayarda açılamadı. Her şey düz haritada gösteriliyor. Nedenini “son hataları göster” söyler."


def destination(lat, lon, zoom=12):
    lat, lon, zoom = float(lat), float(lon), float(zoom)
    if not all(math.isfinite(v) for v in (lat, lon, zoom)) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Geçersiz harita koordinatı")
    return {"lat": lat, "lon": lon, "height": max(120.0, min(24000000.0, 40075000 / 2 ** max(0, min(20, zoom))))}


def _log(line):
    import logging
    logging.getLogger("friday.globe").warning(line)


class EarthPanel(QWidget):
    back_requested = pyqtSignal()
    normal_map_requested = pyqtSignal()
    route_ready = pyqtSignal(object)          # a way found with the fields above the globe, or {"error": …}
    _search_done = pyqtSignal(int, list, str)
    _rows_ready = pyqtSignal(str, int, object, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.view = None
        self._loaded = False
        self._pending = None
        self._search_generation = 0
        self._layers = {name: {"on": False, "turn": 0, "due": 0.0, "busy": False} for name in LAYERS}
        self._said = {}
        self._light = False
        self._drawn_route = self._route = None
        self._no_globe = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 8, 14, 10)
        layout.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(8)
        heading = QLabel("Dünya")
        heading.setFont(px_font(26, QFont.Weight.Light))
        heading.setStyleSheet(f"color: {C.TEXT};")
        head.addWidget(heading)
        head.addSpacing(10)
        self.query = self._field("Şehir, sokak veya adres ara", "Dünya üzerinde yer ara", self.search)
        head.addWidget(self.query, 1)
        self.search_button = self._button("Ara", self.search)
        head.addWidget(self.search_button)
        self.route_button = self._button("Yol tarifi", lambda: (self._show_route_row(self.route_row.isHidden()), self.start.setFocus()))
        head.addWidget(self.route_button)                             # beside the search: the row below holds the layers
        head.addWidget(self._button("Kapat", self.back_requested.emit))
        layout.addLayout(head)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.buttons = {}
        for name, (label, tip, _seconds, _word) in LAYERS.items():
            b = self._button(label, lambda _=False, n=name: self.set_layer(n, not self._layers[n]["on"]))
            b.setToolTip(tip)
            self.buttons[name] = b
            row.addWidget(b)
        self.light_button = self._button("Gece ve gündüz", lambda: self.set_light(not self._light))
        self.light_button.setToolTip("Güneşin şu an aydınlattığı yarıyı gösterir")
        row.addWidget(self.light_button)
        row.addStretch(1)
        panorama = self._button("Sokak görüntüsü", self.open_panorama)
        panorama.setToolTip("Ekranın ortasındaki yerin sokak fotoğraflarını tarayıcıda, Google Haritalar'da açar")
        row.addWidget(panorama)
        self.flat_button = self._button("Düz harita", self.normal_map_requested.emit)
        self.flat_button.setToolTip("3D çizmeyen hafif harita")
        row.addWidget(self.flat_button)
        layout.addLayout(row)

        self.route_row = QWidget()
        way = QHBoxLayout(self.route_row)
        way.setContentsMargins(0, 0, 0, 0)
        way.setSpacing(8)
        self.start = self._field("Nereden", "Yolun başlangıcı", self.find_way)
        self.end = self._field("Nereye", "Yolun sonu", self.find_way)
        self.how = QComboBox()
        self.how.setAccessibleName("Neyle gidilecek")
        for label, value in (("Arabayla", "car"), ("Yürüyerek", "foot"), ("Bisikletle", "bike")):
            self.how.addItem(label, value)
        self.how.setFont(px_font(13))
        self.how.setFixedHeight(34)
        self.how.setStyleSheet(f"QComboBox {{ background: {C.PANEL}; color: {C.TEXT_MED}; border: 1px solid {C.BORDER}; border-radius: 3px; padding: 0 10px; }}"
                               f"QComboBox QAbstractItemView {{ background: {C.PANEL}; color: {C.TEXT}; selection-background-color: {C.PRI_GHO}; }}")
        self.go = self._button("Yolu göster", self.find_way, "primary")
        way.addWidget(self.start, 1)
        way.addWidget(self.end, 1)
        way.addWidget(self.how)
        way.addWidget(self.go)
        self.route_row.hide()
        layout.addWidget(self.route_row)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setFont(px_font(13))
        self.status.setStyleSheet(f"color: {C.TEXT_MED};")
        self.status.hide()
        layout.addWidget(self.status)
        self._rows_ready.connect(self._show_rows)
        self.route_ready.connect(self._way_found)
        self._clock = QTimer(self)
        self._clock.setInterval(2000)
        self._clock.timeout.connect(self._look)
        self._search_done.connect(self._finish_search)
        self._died_at, self._tries, self.flat = 0.0, 0, None
        from gui.globe_view import WAYS, GlobeView, available
        from memory.config_manager import get_globe_way
        self._ways, self._way = WAYS, min(get_globe_way(), len(WAYS) - 1)
        self.again_button = self._button("3D’yi yeniden dene", self.try_globe)
        self.again_button.hide()
        row.insertWidget(row.count() - 2, self.again_button)
        if available():
            # A process of its own: what goes wrong with the graphics card there does not reach FRIDAY.
            self.view = GlobeView(self)
            self.view.loadFinished.connect(self._ready)
            self.view.died.connect(self._globe_died)
            self.view.missing.connect(lambda: self._without_globe(NO_GLOBE))
            layout.addWidget(self.view, 1)
            self._say(OPENING)
            self.view.start(self._ways[self._way])
        else:
            self._without_globe(NO_GLOBE)

    def _globe_died(self, why=""):
        """The globe's process ended. FRIDAY goes on, and the globe is drawn in the next way (gui/globe_view.py, WAYS); the way
        that held is remembered. After the last one the flat map stands in its place with the same layers."""
        self._loaded = False
        now, before = time.monotonic(), self._died_at
        self._died_at = now
        for state in self._layers.values():
            state.update(busy=False, due=0.0)
        _log(f"KÜRE: “{self._ways[self._way]}” yolu bitti: {why}")
        self._tries = self._tries + 1 if now - before < 1800 else 1
        if self._way + 1 < len(self._ways):
            self._way += 1
        elif self._tries > len(self._ways):                    # the last way gets a second chance
            self._without_globe(NOT_HERE)
            return
        from memory.config_manager import save_globe_way
        save_globe_way(self._way)
        self._say(REOPENING)
        QTimer.singleShot(400, self._again)

    def _again(self):
        if self.view is not None and not self.view.running():
            self.view.start(self._ways[self._way])

    def _without_globe(self, why):
        """The flat map in the globe's place, with everything that was on it."""
        if self.view is not None:
            self.view.stop()
            self.view.hide()
        if self.flat is None:
            from gui.flat_world import FlatWorld
            self.flat = FlatWorld(self)
            self.layout().addWidget(self.flat, 1)
        self.flat.show()
        self.again_button.setVisible(self.view is not None)
        self._no_globe = why
        self._ready(True)
        self._count()

    def try_globe(self):
        """The owner asks for the globe again: from the first way on."""
        if self.view is None or self.flat is None:
            return
        self._loaded, self._no_globe, self._way, self._tries = False, "", 0, 0
        self.again_button.hide()
        self.layout().removeWidget(self.flat)
        self.flat.hide()
        self.flat.deleteLater()
        self.flat = None
        for state in self._layers.values():
            state.update(busy=False, due=0.0)
        self.view.show()
        self._say(OPENING)
        self._again()

    def rest(self):
        """Lets go of the graphics card while the page is not on the screen; it is loaded again when it is opened."""
        if self.view is not None and self.flat is None and not self.isVisible():
            self._loaded = False
            self.view.stop()

    # ── parts ──
    def _button(self, label, run, kind="dim"):
        b = QPushButton(label)
        b.setFont(px_font(13))
        b.setFixedHeight(34)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setStyleSheet(btn_css(kind, align="center"))
        b.clicked.connect(lambda _=False: run())
        return b

    def _field(self, hint, name, run):
        f = QLineEdit()
        f.setPlaceholderText(hint)
        f.setAccessibleName(name)
        f.setMaxLength(500)
        f.setFont(px_font(14))
        f.setFixedHeight(34)
        f.setStyleSheet(f"QLineEdit {{ background: {C.DARK}; color: {C.WHITE}; border: 1px solid {C.BORDER}; border-radius: 3px; padding: 0 10px; }}"
                        f"QLineEdit:focus {{ border-color: {C.PRI}; }}")
        f.returnPressed.connect(run)
        return f

    def _say(self, text):
        self.status.setText(text)
        self.status.setVisible(bool(text))

    def _js(self, call, *values):
        if self.flat is not None:
            self.flat.call(call, *values)
        elif self._loaded and self.view:
            self.view.page().runJavaScript(f"window.fridayEarth?.{call}(" + ",".join(json.dumps(v) for v in values) + ")")

    # ── earthquakes, aircraft, events ──
    def set_layer(self, name, on):
        """Shows or hides a layer; while it is shown and the page is open it is looked at again in its own time."""
        state = self._layers[name]
        state.update(on=bool(on), turn=state["turn"] + 1, due=0.0, busy=False)
        self.buttons[name].setStyleSheet(btn_css("on" if on else "dim", align="center"))
        self._said.pop(name, None)
        if on:
            self._say(f"{LAYERS[name][0]} alınıyor…")
            self._look()
        else:
            self._js("draw", "hide", name)
            self._count()

    def clear(self):
        for name, state in self._layers.items():
            if state["on"]:
                self.set_layer(name, False)
        self._show_route_row(False)
        self._say("")

    def set_light(self, on):
        self._light = bool(on)
        self.light_button.setStyleSheet(btn_css("on" if on else "dim", align="center"))
        self._js("light", self._light)

    def _look(self):
        if not (self._loaded and self.isVisible()):
            return
        if self.flat is None:
            self.view.page().runJavaScript("window.earthState?.error", self._page_says)
        now = time.monotonic()
        for name, state in self._layers.items():
            if not state["on"] or state["busy"] or now < state["due"]:
                continue
            state["busy"] = True
            if name == "planes":                # around the middle of the screen
                self._middle(lambda at, t=state["turn"]: self._fetch("planes", t, at))
            else:
                self._fetch(name, state["turn"], None)

    def _page_says(self, error):
        """The process lives but its page cannot draw: the next way."""
        if str(error or "").startswith("3D") and self.flat is None and self.view.running():
            self.view.stop()
            self._globe_died(str(error))

    def _middle(self, then):
        """The place in the middle of the screen, or None."""
        if self.flat is not None:
            then(self.flat.centre())
        else:
            self.view.page().runJavaScript("window.fridayEarth?.centre()", then)

    def _fetch(self, name, turn, at):
        state = self._layers[name]
        if turn != state["turn"]:
            return
        wide = False
        if name == "planes":
            at = at if isinstance(at, dict) else {}
            try:
                spot = destination(at["lat"], at["lon"])
                wide = float(at.get("height") or 0) > FAR_UP
            except (KeyError, TypeError, ValueError):
                spot, wide = {"lat": 0.0, "lon": 0.0}, True
        state["due"] = time.monotonic() + (240 if wide else LAYERS[name][2])

        def work():
            from core import around, world_live as live
            try:
                rows = live.quakes() if name == "quakes" else live.events() if name == "events" else around.last() if name == "found" else live.planes(spot["lat"], spot["lon"], wide)
                error = ""
            except Exception as exc:            # noqa: BLE001 - said on the page
                rows, error = None, str(exc) if isinstance(exc, ConnectionError) else "Canlı veriye ulaşılamadı."
            try:
                self._rows_ready.emit(name, turn, rows, error)
            except RuntimeError as exc:
                _swallowed(exc)                            # the page was closed for good meanwhile
        threading.Thread(target=work, daemon=True, name=f"friday-earth-{name}").start()

    def _show_rows(self, name, turn, rows, error):
        state = self._layers[name]
        if turn != state["turn"]:
            return
        state["busy"] = False
        if rows is None:
            state["due"] = time.monotonic() + 30
            self._said[name] = error + " Yarım dakika sonra yeniden denenecek."
        else:
            self._said[name] = f"{len(rows):,} {LAYERS[name][3]}".replace(",", ".")
            self._js("draw", "show", name, rows)
        self._count()

    def _count(self):
        self._say("   ".join(self._said[n] for n in LAYERS if n in self._said) or self._no_globe)

    # ── the way between two places ──
    def _show_route_row(self, on):
        self.route_row.setVisible(on)
        self.route_button.setStyleSheet(btn_css("on" if on else "dim", align="center"))
        if not on:
            self._drawn_route = self._route = None
            self._js("draw", "route", None)

    def find_way(self):
        start, end = self.start.text().strip(), self.end.text().strip()
        if not self.go.isEnabled():
            return
        if not start or not end:
            (self.end if start else self.start).setFocus()
            return
        self.go.setEnabled(False)
        self._say("Yol aranıyor…")

        def work():
            from plugins import _map_route
            found = []

            class Here:
                show_route = staticmethod(found.append)
            try:
                told = _map_route.start({"origin": start, "destination": end, "way": self.how.currentData()}, Here)
            except Exception:                   # noqa: BLE001 - said on the page
                told = "Yol bulunamadı. Bağlantıyı ve yer adlarını kontrol et."
            try:
                self.route_ready.emit(found[0] if found else {"error": told.replace("status=failed ", "")})
            except RuntimeError as exc:
                _swallowed(exc)                             # the page was closed for good meanwhile
        threading.Thread(target=work, daemon=True, name="friday-earth-way").start()

    def _way_found(self, got):
        self.go.setEnabled(True)
        if "error" in got:
            self._say(got["error"])
        else:
            self._count()
            self.show_route(got)

    def show_route(self, got):
        """Draws the way and shows its length and time over the globe."""
        from plugins._map_route import WAYS, distance, duration
        self._show_route_row(True)
        self.start.setText(got["start"])
        self.end.setText(got["end"])
        self.how.setCurrentIndex(max(0, self.how.findData(got["way"])))
        self._pending, self._route = None, got
        self._drawn_route = {"points": got["points"], "start": got["start"], "end": got["end"], "metres": got["distance"], "far": distance(got["distance"]), "long": duration(got["duration"]),
                             "how": f"{WAYS[got['way']][0].capitalize()}, canlı trafik hesaba katılmadan"}
        self._js("draw", "route", self._drawn_route)

    def open_panorama(self):
        if not self._loaded:
            return
        def open_point(point):
            if not isinstance(point, dict):
                self._say("Önce haritada bir yere yakınlaşın.")
                return
            try:
                p = destination(point["lat"], point["lon"])
            except (KeyError, TypeError, ValueError):
                return
            from PyQt6.QtGui import QDesktopServices
            url = QUrl("https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=" + str(p["lat"]) + "," + str(p["lon"]))
            if not QDesktopServices.openUrl(url):
                self._say("Sokak panoraması tarayıcıda açılamadı.")
        self._middle(open_point)

    def _ready(self, ok):
        self._loaded = ok
        if ok:
            if self.status.text() in (OPENING, REOPENING):
                self._count()
            self._js("look", {"pri": C.PRI, "acc": C.ACC, "bg": C.BG, "panel": C.PANEL, "edge": C.BORDER, "text": C.TEXT, "soft": C.TEXT_MED})
            self._js("light", self._light)
            if self._drawn_route:
                self._js("draw", "route", self._drawn_route)
            self._look()
            # loadFinished may arrive after hideEvent; the page must inherit
            # the current Qt visibility, not restart its default render loop.
            self._js("setActive", self.isVisible())
        if ok and self._pending is not None:
            self.go_to(**self._pending)
        elif not ok:
            self._say("Dünya ekranı yüklenemedi. “Düz harita”yı kullanabilirsin.")

    def go_to(self, lat, lon, zoom=12):
        point = destination(lat, lon, zoom)
        self._pending = dict(lat=lat, lon=lon, zoom=zoom)
        self._js("goTo", point)

    def search(self):
        query = self.query.text().strip()
        if not query or not self.search_button.isEnabled():
            return
        self._search_generation += 1
        generation = self._search_generation
        self.search_button.setEnabled(False)
        self._say("Yer aranıyor…")

        def work():
            try:
                from plugins.normal_map import find as search
                places, error = search(query), ""
            except Exception:
                places, error = [], "Yer arama servisine ulaşılamadı; mevcut görünüm korundu."
            try:
                self._search_done.emit(generation, places, error)
            except RuntimeError as exc:
                _swallowed(exc)                             # the page was closed for good meanwhile
        threading.Thread(target=work, daemon=True, name="friday-earth-search").start()

    def _finish_search(self, generation, places, error):
        if generation != self._search_generation:
            return
        self.search_button.setEnabled(True)
        # A place the search service answered with broken coordinates must not
        # raise out of a Qt slot (that ends the app on some builds).
        places = [p for p in places if isinstance(p, dict) and self._valid_place(p)]
        if len(places) == 1:
            self.show_place(places[0])
        elif places:
            from PyQt6.QtWidgets import QInputDialog
            names = [str(p["name"]) for p in places]
            name, ok = QInputDialog.getItem(self, "Yer seç", "Eşleşen yerler", names, 0, False)
            if ok:
                self.show_place(places[names.index(name)])
            else:
                self._say("Yer seçimi iptal edildi.")
        else:
            self._say(error or "Yer bulunamadı; şehir veya ülkeyi de belirt.")

    def show_place(self, p):
        self.go_to(p["lat"], p["lon"], p.get("zoom", 12))
        self._say(str(p.get("name") or ""))

    @staticmethod
    def _valid_place(place) -> bool:
        try:
            destination(place["lat"], place["lon"], place.get("zoom", 12))
            return True
        except (KeyError, TypeError, ValueError):
            return False

    def showEvent(self, event):
        super().showEvent(event)
        if self.view and self.flat is None:
            if not self.view.running():
                self._again()                              # it rested
            self.view.page().runJavaScript("window.fridayEarth?.setActive(true)")
        self._clock.start()
        self._look()

    def hideEvent(self, event):
        super().hideEvent(event)
        if self.view and self.flat is None:
            self.view.page().runJavaScript("window.fridayEarth?.setActive(false)")
        self._clock.stop()
