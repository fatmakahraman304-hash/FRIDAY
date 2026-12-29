"""The way between two places asked for inside the whole FRIDAY window, as the user does it: a real window, a real globe, real services.

python tools/verify_route_in_friday.py [rounds] [folder for pictures]        exit code 0: she is still there at the end
"""
from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
ASKED = (("Mağusa", "Lefkoşa"), ("Lefkoşa", "Girne"), ("İstanbul", "Ankara"), ("Mağusa", "Karpaz"), ("Berlin", "Roma"))


def main() -> int:
    from core import logbook
    logbook.install(Path(tempfile.mkdtemp()) / "logs")
    sys.setswitchinterval(0.001)
    from PyQt6.QtGui import QImage
    from PyQt6.QtWidgets import QWidget

    from ui import FridayUI
    ui = FridayUI("")
    app, win = ui._app, ui._win
    from core import window_flash
    window_flash.start(app, win, notify=ui.write_log)
    from gui import collector
    collector.start(app)
    from memory import config_manager
    config_manager.get_globe_way = lambda: 0
    config_manager.save_globe_way = lambda way: None
    from gui.click_fx import install
    install(app)

    def pump(seconds):
        end, last, worst = time.monotonic() + seconds, time.monotonic(), 0.0
        while time.monotonic() < end:
            app.processEvents()
            now = time.monotonic()
            worst, last = max(worst, now - last), now
            time.sleep(.002)
        return round(worst * 1000)
    pump(2)
    win.hud.end_opening()
    win.hud.state = "LISTENING"
    handle = int(win.winId())
    ui.show_world_map(True)
    print("Dünya açıldı, en uzun donma", pump(12), "ms; pencere aynı:", handle == int(win.winId()), flush=True)
    from plugins import normal_map
    panel = win._earth_explorer
    died = []
    panel.view.died.connect(died.append)
    out = Path(sys.argv[2] if len(sys.argv) > 2 else tempfile.mkdtemp())
    out.mkdir(parents=True, exist_ok=True)

    def picture(name):
        """What the user sees, taken from the screen itself: is there a globe in the globe's place?"""
        import numpy as np
        from PIL import ImageGrab
        shot = ImageGrab.grab()
        shot.save(out / (name + ".png"))
        scale = win.devicePixelRatioF()
        place = panel.flat or panel.view
        corner = place.mapToGlobal(place.rect().topLeft())
        x, y, w, h = (round(v * scale) for v in (corner.x(), corner.y(), place.width(), place.height()))
        spread = float(np.asarray(shot.convert("L").crop((x, y, x + w, y + h)), np.float32).std())
        print("görüntü", name, "canlılık", round(spread, 1), flush=True)
        return spread

    def ask(code):
        got = []
        panel.view.page().runJavaScript(code, got.append)
        end = time.monotonic() + 8
        while not got and time.monotonic() < end:
            pump(.05)
        return got[0] if got else None
    card_seen = 1.0
    for overlay in win.findChildren(QWidget):                 # a fresh computer asks for the key first
        if type(overlay).__name__ == "SetupOverlay":
            pump(1)
            picture("0-kart-ustte")
            import numpy as np
            from PIL import ImageGrab
            scale, corner = win.devicePixelRatioF(), overlay.mapToGlobal(overlay.rect().topLeft())
            box = [round(v * scale) for v in (corner.x(), corner.y(), corner.x() + overlay.width(), corner.y() + overlay.height())]
            seen = np.asarray(ImageGrab.grab().convert("L").crop(box), np.float32)
            own = overlay.grab().toImage().convertToFormat(QImage.Format.Format_Grayscale8)
            bits = own.constBits()
            bits.setsize(own.sizeInBytes())
            own = np.frombuffer(bits, np.uint8).reshape(own.height(), own.bytesPerLine())[:seen.shape[0], :seen.shape[1]].astype(np.float32)
            card_seen = float(np.corrcoef(own.ravel(), seen[:own.shape[0], :own.shape[1]].ravel())[0, 1])
            print("kürenin üstündeki kart ekranda (1 = aynısı):", round(card_seen, 3), flush=True)
            overlay.hide()
    pump(1)
    for turn in range(int(sys.argv[1]) if len(sys.argv) > 1 else 2):
        for origin, target in ASKED:
            said = []
            worker = threading.Thread(target=lambda: said.append(normal_map.run({"action": "route", "origin": origin, "destination": target}, ui)), daemon=True)
            worker.start()
            worst = 0
            while worker.is_alive():
                worst = max(worst, pump(.2))
            ui.set_state("SPEAKING") if hasattr(ui, "set_state") else None
            worst = max(worst, pump(6))
            ui.set_state("LISTENING") if hasattr(ui, "set_state") else None
            state = []
            panel.view.page().runJavaScript("JSON.stringify([earthState.trip,earthState.error,earthState.frame,Math.round(earthState.height)])", state.append)
            pump(1)
            shown = win._hud_cam_stack.currentWidget() is panel
            print(f"{turn} {origin} → {target}: {said[0][:70]!r} · küre {state} · Dünya önde: {shown} · donma {worst} ms", flush=True)
    panel.start.setText("Girne")
    panel.end.setText("Güzelyurt")
    panel.find_way()
    pump(12)
    print("yazarak:", panel.status.text(), panel.start.text(), panel.end.text(), "ölen küre:", died, flush=True)
    good = not died and card_seen > .9 and picture("1-yol") > 8
    if sys.platform == "win32":
        import ctypes
        middle = panel.view.mapToGlobal(panel.view.rect().center()) * win.devicePixelRatioF()
        user = ctypes.windll.user32
        before = ask("earthState.height")
        user.SetCursorPos(middle.x(), middle.y())
        for _ in range(4):
            user.mouse_event(0x0800, 0, 0, 120, 0)
            pump(.3)
        pump(2)
        near = ask("earthState.height")
        place = ask("JSON.stringify(fridayEarth.centre())")
        user.mouse_event(2, 0, 0, 0, 0)
        for _ in range(10):
            user.mouse_event(1, 12, 6, 0, 0)
            pump(.05)
        user.mouse_event(4, 0, 0, 0, 0)
        pump(2)
        print("tekerlek", before, "→", near, "· sürükleme", place, "→", ask("JSON.stringify(fridayEarth.centre())"), "· klavye FRIDAY'de:", win.isActiveWindow(), flush=True)
        good = good and near < before
    import psutil
    page = psutil.Process(panel.view._proc.proc.pid)
    for one in [page, *page.children(recursive=True)]:         # in a .venv the real one is a child
        one.suspend()        # it hangs, as a card's driver can
    print("küre dondu; FRIDAY'in en uzun donması", pump(45), "ms;", died[-1:], flush=True)
    good = good and len(died) == 1 and picture("2-donmadan-sonra") > 8

    def drivers():
        """What the globe's process has loaded of Windows' ways to the graphics card."""
        names = set()
        for one in [psutil.Process(panel.view._proc.proc.pid), *psutil.Process(panel.view._proc.proc.pid).children(recursive=True)]:
            try:
                names |= {Path(m.path).name.lower() for m in one.memory_maps()}
            except psutil.Error:
                continue
        return sorted(n for n in names if n.startswith(("d3d1", "dxgi", "opengl32", "nvwgf", "igd", "atidx")))
    print("kartsız yolda yüklenen:", panel.view.way, drivers(), flush=True)
    good = good and panel.view.way == "software"
    panel.view._proc.proc.kill()                               # it ends, as when a card's driver fails
    print("küre çöktü; donma", pump(30), "ms", panel.view.way, drivers(), flush=True)
    good = good and panel.view.way == "pictures" and picture("3-resimle") > 8 and ask("earthState.trip") == "Girne → Güzelyurt"
    panel.set_layer("quakes", True)
    print("depremlerle donma", pump(10), "ms;", panel.status.text(), ask("JSON.stringify(earthState.layers)"), flush=True)
    for _ in range(2):
        panel.view._proc.proc.kill()
        pump(20)
    print("küre hiç durmadı:", panel.flat, panel.status.text(), flush=True)
    good = good and panel.flat is not None and picture("4-duz-harita") > 8 and bool(panel.flat.route_points)
    print("FRIDAY ayakta:", win.isVisible(), "aynı pencere:", handle == int(win.winId()), "SONUÇ:", "TAMAM" if good else "OLMADI", flush=True)
    os._exit(0 if good else 3)


if __name__ == "__main__":
    main()
