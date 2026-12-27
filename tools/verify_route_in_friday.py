"""The way between two places asked for inside the whole FRIDAY window, as the user does it: a real window, a real globe, real services.

python tools/verify_route_in_friday.py [rounds]        exit code 0: she is still there at the end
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
    from ui import FridayUI
    ui = FridayUI("")
    app, win = ui._app, ui._win
    from core import window_flash
    window_flash.start(app, win, notify=ui.write_log)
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
    panel.view.page().renderProcessTerminated.connect(lambda how, code: died.append((str(how), code)))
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
    if "--kart" in sys.argv:                                  # the graphics card's side breaks: what is left of FRIDAY?
        from PyQt6.QtCore import QUrl
        from PyQt6.QtWebEngineCore import QWebEnginePage
        broken = QWebEnginePage(win)
        broken.load(QUrl("chrome://" + sys.argv[sys.argv.index("--kart") + 1]))
        print("ekran kartı bozuldu, donma", pump(15), "ms; FRIDAY duruyor", flush=True)
    panel.start.setText("Girne")
    panel.end.setText("Güzelyurt")
    panel.find_way()
    pump(12)
    print("yazarak:", panel.status.text(), panel.start.text(), panel.end.text(), "ölen küre:", died, flush=True)
    os._exit(0 if not died else 3)


if __name__ == "__main__":
    main()
