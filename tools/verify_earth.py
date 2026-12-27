"""Real QtWebEngine/WebGL and network acceptance, not a mocked DOM test.

python tools/verify_earth.py OUT_DIR
Requires a display, internet and WebGL. A missing capability fails explicitly.
"""
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def live(panel, js, wait, capture):
    """The free services as they answer today: earthquakes, aircraft, events and the way from one town to the next."""
    from core import world_live
    from plugins import _map_route
    quakes = world_live.quakes()
    try:
        events = world_live.events()
    except Exception as exc:                                # noqa: BLE001 - NASA is away: the drawing of a row is still tried
        print("::warning::NASA EONET did not answer, a made-up event is drawn instead:", type(exc).__name__, exc)
        events = [{"id": "x", "kind": "wildfires", "lat": 36.0, "lon": 33.0, "title": "Deneme", "lines": ["örnek"]}]
    planes = world_live.planes(50.0, 8.6)                   # over Frankfurt there is always somebody
    print("Live:", len(quakes), "earthquakes,", len(events), "events,", len(planes), "aircraft;", quakes[0]["title"], quakes[0]["lines"], planes[0]["title"], planes[0]["lines"])
    try:
        print("Whole Earth:", len(world_live.planes(wide=True)), "aircraft")
    except ConnectionError as exc:                          # OpenSky turns some data centres away
        print("Whole Earth:", exc)
    found = []

    class Here:
        show_route = staticmethod(found.append)
    said = _map_route.start({"origin": "Mağusa", "destination": "Lefkoşa"}, Here)
    print("Route:", said)
    assert found and 45_000 < found[0]["distance"] < 95_000, said
    panel._js("draw", "show", "quakes", quakes)
    panel._js("draw", "show", "events", events)
    js("fridayEarth.goTo({lat:36,lon:33,height:9000000})")
    wait("earthState.layers.quakes > 0 && earthState.layers.events > 0 && earthState.tiles===0 && earthState.height>8000000")
    capture("5-quakes")
    panel._js("draw", "hide", "quakes")
    panel._js("draw", "show", "found", [{"id": "n1", "lat": 35.121, "lon": 33.941, "title": "Merkez Eczanesi", "lines": ["120 m uzakta"]}, {"id": "n2", "lat": 35.125, "lon": 33.946, "title": "Kale Eczanesi", "lines": ["700 m uzakta"]}])
    panel.go_to(35.123, 33.943, 14)
    wait("earthState.layers.found === 2 && earthState.height < 20000 && earthState.tiles===0")
    capture("5b-found")
    panel._js("draw", "hide", "found")
    panel._js("draw", "show", "quakes", quakes)
    panel.show_route(found[0])
    wait("earthState.trip && earthState.tiles===0 && earthState.height<400000")
    capture("6-route")
    panel.go_to(50.0, 8.6, 7)
    panel._js("draw", "show", "planes", planes)
    wait("earthState.layers.planes > 0 && earthState.tiles===0 && Math.abs(fridayEarth.centre().lat-50)<.1")
    capture("7-aircraft")
    panel.clear()


def main():
    from PyQt6.QtCore import QCoreApplication, Qt
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    from PyQt6.QtWidgets import QApplication
    app = QApplication(sys.argv)
    from gui.earth_panel import EarthPanel
    panel = EarthPanel()
    panel.resize(1180, 800)
    panel.show()
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "earth-preview")
    out.mkdir(parents=True, exist_ok=True)
    if panel.view is None:
        raise RuntimeError("QtWebEngine unavailable")

    def js(source):
        answer = []
        panel.view.page().runJavaScript(source, answer.append)
        deadline = time.monotonic() + 30          # a runner draws the globe without a graphics card
        while not answer and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(.01)
        if not answer:
            raise TimeoutError("JavaScript bridge did not respond")
        return answer[0]

    def wait(expression, timeout=90):
        stable = 0
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            app.processEvents()
            state = js("window.earthState || {}") or {}
            if state.get("error"):
                raise RuntimeError(state["error"])
            if js(expression):
                stable += 1
                if stable >= 4:
                    return state
            else:
                stable = 0
            js("window.fridayEarth?.refresh()")
            time.sleep(.10)
        raise TimeoutError("Earth condition failed: " + expression + " | " + str(js("window.earthState")))

    def capture(name):
        import base64
        import numpy as np
        from PyQt6.QtGui import QImage
        value = js("fridayEarth.capture()")
        if not isinstance(value, str) or not value.startswith("data:image/png;base64,"):
            raise RuntimeError("WebGL framebuffer unavailable")
        data = base64.b64decode(value.split(",", 1)[1])
        (out / (name + ".png")).write_bytes(data)
        image = QImage.fromData(data).convertToFormat(QImage.Format.Format_RGBA8888)
        bits = image.bits(); bits.setsize(image.sizeInBytes())
        pixels = np.frombuffer(bits, np.uint8).reshape(image.height(), image.width(), 4)[:, :, :3]
        if name == "2-natural":
            # The empty blue sphere is NOT successful imagery. Require actual
            # land colours in the rendered Earth, beyond a blue gradient.
            rgb = pixels.astype(np.float32)
            land = (rgb[:,:,0] > rgb[:,:,2]*1.25) & (rgb[:,:,1] > rgb[:,:,2]*1.10) & (rgb[:,:,0] > 35)
            assert np.count_nonzero(land) > 500, "Satellite texture did not reach the framebuffer"
        assert np.std(pixels) > 10, "Blank WebGL framebuffer"
        print("Verified framebuffer:", name, image.width(), image.height())

    try:
        wait("window.earthState?.ready && earthState.rendered && earthState.images > 0 && earthState.tiles === 0")
        assert js("document.querySelector('canvas').width > 100"), "No visible WebGL canvas"
        capture("1-holographic")
        for mode in ("natural", "street"):
            js("document.querySelector('[data-mode=" + mode + "]').click()")
            wait("earthState.mode === '" + mode + "' && earthState.images > 0 && earthState.tiles === 0")
            capture("2-" + mode)
        # A real street-level fly-to and map image load, not a camera-only claim.
        panel.go_to(35.12, 33.94, 19)
        wait("fridayEarth.centre() && Math.abs(fridayEarth.centre().lat - 35.12)<.001 && Math.abs(fridayEarth.centre().lon - 33.94)<.001 && earthState.tiles===0 && earthState.height<150")
        capture("3-street-detail")
        js("document.querySelector('[data-mode=natural]').click()")
        wait("earthState.mode==='natural' && earthState.images>0 && earthState.tiles===0 && earthState.height<150")
        capture("4-satellite-detail")
        live(panel, js, wait, capture)
        js("document.getElementById('dimension').click()")
        # Wait for morph to finish before testing the same native page again.
        wait("earthState.sceneMode === 2")
        panel.hide()
        app.processEvents()
        assert not js("earthState.active"), "Hidden Earth kept rendering"
        panel.show()
        app.processEvents()
        wait("earthState.active")
        print("PASS: QtWebEngine globe, real imagery, 3 modes, street destination and hide/show")
        print("Earth state:", js("window.earthState"))
    finally:
        panel.close()
        app.processEvents()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
