"""Where FRIDAY's window stands still, screen by screen.

    python tools/measure_smoothness.py [--seconds 1.5] [--json out.json]

Every screen of the interface tour (gui/ui_tour.py) is opened in a hidden window of 1920 x 1080. Measured on the window's thread:
the longest single wait while it opens, what it was doing then, and the share of the thread the screen needs while nobody touches it."""
from __future__ import annotations

import argparse
import collections
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class Sampler(threading.Thread):
    """What the window's thread does, looked at two hundred times a second."""

    def __init__(self):
        super().__init__(daemon=True)
        self.main, self.rows, self.on = threading.get_ident(), collections.Counter(), False

    def run(self):
        while True:
            time.sleep(.005)
            if not self.on:
                continue
            frame, lines = sys._current_frames().get(self.main), []
            while frame is not None and len(lines) < 2:
                name = frame.f_code.co_filename
                if name.startswith(str(ROOT)) and not name.endswith(("measure_smoothness.py", "ui_tour.py")):
                    lines.append(f"{Path(name).name}:{frame.f_lineno} {frame.f_code.co_name}")
                frame = frame.f_back
            if lines:
                self.rows[" < ".join(lines)] += 1


def turn(app, seconds: float) -> float:
    """Longest single wait."""
    end, longest = time.monotonic() + seconds, 0.0
    while time.monotonic() < end:
        at = time.perf_counter()
        app.processEvents()
        longest = max(longest, time.perf_counter() - at)
        time.sleep(.001)
    return longest


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=1.5)
    ap.add_argument("--json")
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--no-sandbox"
    home = tempfile.mkdtemp()
    os.environ["HOME"] = os.environ["USERPROFILE"] = home
    from PyQt6.QtWidgets import QApplication
    app = QApplication([])
    from gui import ui_tour
    from gui.window import MainWindow
    rows, sampler = [], Sampler()
    sampler.start()
    with mock.patch("core.open_page.page", return_value=True), mock.patch("core.wake_word.is_ready", return_value=False), \
            mock.patch.object(MainWindow, "_check_config", lambda self: True):
        at = time.perf_counter()
        w = MainWindow()
        w.resize(1920, 1080)
        w.show()
        print(f"pencere {time.perf_counter() - at:.2f} sn", flush=True)
        w.hud.end_opening()
        turn(app, 4)
        base = ui_tour.snapshot(w)

        def look(title, opener):
            sampler.rows.clear()
            sampler.on = True
            at = time.perf_counter()
            try:
                opener()
            except Exception as exc:
                print("   ", title, type(exc).__name__, exc)
            clicked = time.perf_counter() - at
            opening = max(clicked, turn(app, .8))
            why = sampler.rows.most_common(3)
            turn(app, .7)
            sampler.rows.clear()
            cpu = time.thread_time()
            still = turn(app, args.seconds)
            cpu = (time.thread_time() - cpu) / args.seconds
            sampler.on = False
            rest = sampler.rows.most_common(3)
            rows.append({"title": title, "open_ms": round(opening * 1000), "rest_ms": round(still * 1000), "rest_share": round(cpu * 100),
                         "open_by": why, "rest_by": rest})
            print(f"{opening * 1000:6.0f} ms açılış  {still * 1000:5.0f} ms en uzun  {cpu * 100:4.0f}% durgun   {title}", flush=True)
            for name, n in (why if opening > .12 else []):
                print(f"            açılış {n * 5} ms  {name}")
            for name, n in (rest if cpu > .12 else []):
                print(f"            durgun {n * 5} ms  {name}")
        look("Ana ekran", lambda: None)
        for title, opener, _button, _esc in ui_tour.entries(w, False):
            if args.only and not any(x in title.lower() for x in args.only.lower().split(",")):
                continue
            ui_tour.reset(w, base)
            look(title, opener)
            ui_tour.reset(w, base)
            turn(app, .3)
            look(title + " (ikinci kez)", opener)
        ui_tour.reset(w, base)
    if args.json:
        Path(args.json).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
