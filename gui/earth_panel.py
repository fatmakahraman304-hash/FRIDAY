"""Dünya: a real globe with earthquakes, aircraft, nature's events and the way between two places on it.

The page is isolated: no Python bridge, no credentials, no camera, and only its own files, the map pictures and the globe's
engine may load. What is drawn on it is fetched here (core/world_live.py) and handed over as plain rows."""
from __future__ import annotations

import json
import math
import threading
import time
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QComboBox, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit

from core.swallowed import note as _swallowed
from gui.style import btn_css, px_font
from gui.theme import C

EARTH_ROOT = Path(__file__).resolve().parent.parent / "web" / "earth"
# layer: (its button, what it shows, seconds between two looks, the word for its number)
LAYERS = {"quakes": ("Depremler", "Son 24 saatin depremleri: ne kadar büyükse daire o kadar büyük, son bir saattekiler kırmızı", 300, "deprem (24 saat)"),
          "planes": ("Uçaklar", "Şu an havada olan uçaklar; üstüne tıklayınca uçuşu, yüksekliği ve hızı görünür", 10, "uçak"),
          "events": ("Yangın ve fırtına", "Süren orman yangınları, fırtınalar, yanardağlar ve seller (NASA)", 1800, "doğa olayı"),
          "found": ("Yakındakiler", "Sesle son aranan yerler: “Mağusa'da eczane”, “yakınımdaki nalbur”", 3600, "yer")}
FAR_UP = 3_000_000          # metres: above this the aircraft of the whole Earth are shown, and asked for seldom
NO_GLOBE = "3D dünya için PyQt6-WebEngine gerekiyor. “Düz harita” çalışır."
REMOTE_HOSTS = frozenset({"cesium.com", "services.arcgisonline.com"})


def allowed_resource(url: QUrl) -> bool:
    if url.scheme() in ("data", "blob", "qrc"):
        return True
    if url.scheme() == "https":
        return url.host() in REMOTE_HOSTS and url.port(443) == 443 and not url.userInfo()
    if url.isLocalFile():
        return Path(url.toLocalFile()).resolve() in {
            EARTH_ROOT / name for name in ("index.html", "earth.js", "layers.js", "earth.css")
        }
    return False


def destination(lat, lon, zoom=12):
    lat, lon, zoom = float(lat), float(lon), float(zoom)
    if not all(math.isfinite(v) for v in (lat, lon, zoom)) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Geçersiz harita koordinatı")
    return {"lat": lat, "lon": lon, "height": max(120.0, min(24000000.0, 40075000 / 2 ** max(0, min(20, zoom))))}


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
        self._drawn_route = None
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
        try:
            from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor
            from PyQt6.QtWebEngineWidgets import QWebEngineView

            class Resources(QWebEngineUrlRequestInterceptor):
                def interceptRequest(self, request):
                    request.block(not allowed_resource(request.requestUrl()))

            class Page(QWebEnginePage):
                def acceptNavigationRequest(self, url, kind, main_frame):
                    return main_frame and url.isLocalFile() and Path(url.toLocalFile()).resolve() == EARTH_ROOT / "index.html"

                def chooseFiles(self, mode, old_files, accepted_types):
                    return []

                def createWindow(self, kind):
                    return None

            self.profile = QWebEngineProfile(self)  # off the record, no login cookies
            self.interceptor = Resources(self.profile)
            self.profile.setUrlRequestInterceptor(self.interceptor)
            self.view = QWebEngineView(self)
            page = Page(self.profile, self.view)
            options = QWebEngineSettings.WebAttribute
            page.settings().setAttribute(options.LocalContentCanAccessRemoteUrls, True)
            # Only the three bundled files pass the request interceptor.
            page.settings().setAttribute(options.LocalContentCanAccessFileUrls, True)
            for option in (options.JavascriptCanOpenWindows,
                           options.LocalStorageEnabled, options.ScreenCaptureEnabled):
                page.settings().setAttribute(option, False)
            page.featurePermissionRequested.connect(lambda origin, feature: page.setFeaturePermission(
                origin, feature, QWebEnginePage.PermissionPolicy.PermissionDeniedByUser))
            self.view.setPage(page)
            page.renderProcessTerminated.connect(self._globe_died)
            self.view.loadFinished.connect(self._ready)
            layout.addWidget(self.view, 1)
            self.view.load(QUrl.fromLocalFile(str(EARTH_ROOT / "index.html")))
            # QObject children are destroyed in creation order. The profile
            # must outlive the page; detach it and explicitly schedule page
            # deletion first when the panel is destroyed.
            self.profile.setParent(None)
            self.destroyed.connect(page.deleteLater)
            self.destroyed.connect(self.profile.deleteLater)
        except ImportError:
            self._say(NO_GLOBE)
        if self.view is None:
            layout.addStretch(1)

    def _globe_died(self, _how=None, _code=0):
        """The globe's own process ended (a tired graphics card). FRIDAY goes on; the globe comes back by itself, twice."""
        self._loaded = False
        self._deaths = getattr(self, "_deaths", 0) + 1
        for state in self._layers.values():
            state.update(busy=False, due=0.0)
        if self._deaths > 2:
            self._say("3D dünya ekran kartını zorluyor, kapattım. “Düz harita” çalışır.")
            return
        self._say("Dünya yeniden açılıyor…")
        QTimer.singleShot(800, self._again)

    def _again(self):
        if self.view is not None and not self._loaded:
            self.view.load(QUrl.fromLocalFile(str(EARTH_ROOT / "index.html")))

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
        if self._loaded and self.view:
            self.view.page().runJavaScript(f"window.fridayEarth?.{call}(" + ",".join(json.dumps(v) for v in values) + ")")

    # ── earthquakes, aircraft, events ──
    def set_layer(self, name, on):
        """Shows or hides a layer; while it is shown and the page is open it is looked at again in its own time."""
        if self.view is None:
            self._say(NO_GLOBE)
            return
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
        if not (self._loaded and self.view and self.isVisible()):
            return
        now = time.monotonic()
        for name, state in self._layers.items():
            if not state["on"] or state["busy"] or now < state["due"]:
                continue
            state["busy"] = True
            if name == "planes":                # around the middle of the screen
                self.view.page().runJavaScript("window.fridayEarth?.centre()", lambda at, t=state["turn"]: self._fetch("planes", t, at))
            else:
                self._fetch(name, state["turn"], None)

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
        self._say("   ".join(self._said[n] for n in LAYERS if n in self._said))

    # ── the way between two places ──
    def _show_route_row(self, on):
        self.route_row.setVisible(on)
        self.route_button.setStyleSheet(btn_css("on" if on else "dim", align="center"))
        if not on:
            self._drawn_route = None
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
        self._pending = None
        self._drawn_route = {"points": got["points"], "start": got["start"], "end": got["end"], "metres": got["distance"], "far": distance(got["distance"]), "long": duration(got["duration"]),
                             "how": f"{WAYS[got['way']][0].capitalize()}, canlı trafik hesaba katılmadan"}
        self._js("draw", "route", self._drawn_route)

    def open_panorama(self):
        if not self.view or not self._loaded:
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
        self.view.page().runJavaScript("window.fridayEarth?.centre()", open_point)

    def _ready(self, ok):
        self._loaded = ok
        if ok and self.view:
            self._js("look", {"pri": C.PRI, "acc": C.ACC, "bg": C.BG, "panel": C.PANEL, "edge": C.BORDER, "text": C.TEXT, "soft": C.TEXT_MED})
            self._js("light", self._light)
            if self._drawn_route:
                self._js("draw", "route", self._drawn_route)
            self._look()
            # loadFinished may arrive after hideEvent; the page must inherit
            # the current Qt visibility, not restart its default render loop.
            self.view.page().runJavaScript("window.fridayEarth?.setActive(" + json.dumps(self.isVisible()) + ")")
        if ok and self._pending is not None:
            self.go_to(**self._pending)
        elif not ok:
            self._say("Dünya ekranı yüklenemedi. “Düz harita”yı kullanabilirsin.")

    def go_to(self, lat, lon, zoom=12):
        point = destination(lat, lon, zoom)
        self._pending = dict(lat=lat, lon=lon, zoom=zoom)
        if self._loaded and self.view:
            self.view.page().runJavaScript("window.fridayEarth?.goTo(" + json.dumps(point) + ")")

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
        if self.view:
            self.view.page().runJavaScript("window.fridayEarth?.setActive(true)")
        self._clock.start()
        self._look()

    def hideEvent(self, event):
        super().hideEvent(event)
        if self.view:
            self.view.page().runJavaScript("window.fridayEarth?.setActive(false)")
        self._clock.stop()
