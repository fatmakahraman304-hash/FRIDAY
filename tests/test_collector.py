"""A way asked for ended FRIDAY: Python's collector, started in the worker that read the answer, emptied a slot the window's
thread was just calling (27.12.2026)."""
import gc
import os
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# A closed card with a running timer, and a long way read in a worker: without the collector's own place this ends in a second.
SCRIPT = """
import json, os, threading, time
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QWidget
app = QApplication(["x"])
from gui import collector
collector.start(app)
answer = json.dumps({"points": [[33.9 + i / 1e4, 35.1] for i in range(4000)], "legs": [{"x": i} for i in range(500)]})
class Card(QWidget):
    def __init__(self):
        super().__init__()
        n = [0]
        def tick():
            n[0] += 1
            self.update()
        self.t = QTimer(self)
        self.t.timeout.connect(tick)
        self.t.start(0)
        self.show()
collector._timer.setInterval(20)
for _ in range(150):
    c = Card()
    end = time.time() + .004
    while time.time() < end:
        app.processEvents()
    c.hide()
    del c
    t = threading.Thread(target=lambda: [json.loads(answer) for _ in range(6)])
    t.start()
    while t.is_alive():
        app.processEvents()
print("AYAKTA", flush=True)
os._exit(0)
"""


class Collector(unittest.TestCase):
    def test_a_long_answer_read_in_a_worker_does_not_end_the_window(self):
        got = subprocess.run([sys.executable, "-c", SCRIPT], cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT)}, capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=180)
        self.assertIn("AYAKTA", got.stdout, got.stderr[-800:])

    def test_it_collects_on_the_windows_thread_only_and_does_collect(self):
        from PyQt6.QtWidgets import QApplication

        from gui import collector
        app = Collector.app = QApplication.instance() or QApplication(["x"])      # held: nobody else does
        self.addCleanup(collector.stop)
        collector.start(app)
        self.assertFalse(gc.isenabled())
        seen = []

        def spy(phase, _info):
            seen.append(threading.current_thread() is threading.main_thread())
        gc.callbacks.append(spy)
        self.addCleanup(gc.callbacks.remove, spy)

        class Ring:
            alive = 0

            def __init__(self):
                self.me = self
                Ring.alive += 1

            def __del__(self):
                Ring.alive -= 1
        worker = threading.Thread(target=lambda: [Ring() for _ in range(5000)])
        worker.start()
        worker.join()
        self.assertEqual(seen, [])
        self.assertEqual(collector.look(), 0)
        self.assertEqual(Ring.alive, 0)
        collector._timer.setInterval(5)
        [Ring() for _ in range(5000)]
        end = time.monotonic() + 3
        while Ring.alive and time.monotonic() < end:
            app.processEvents()
        self.assertEqual(Ring.alive, 0)
        self.assertTrue(all(seen))

    def test_nothing_waits_for_destroyed_with_a_slot_of_python(self):
        """Such a slot may be half collected when Qt calls it."""
        found = [f"{p.relative_to(ROOT)}:{n}" for folder in ("gui", "code_chat", "core", "plugins") for p in (ROOT / folder).rglob("*.py")
                 for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1) if "destroyed.connect(lambda" in line or "destroyed.connect(functools" in line]
        self.assertEqual(found, [])
