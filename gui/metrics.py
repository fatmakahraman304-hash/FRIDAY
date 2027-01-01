"""The figures on the main window: processor, memory, network, graphics card and heat. One thread measures, the window only reads what was measured last."""
from __future__ import annotations

import threading
import time

import psutil

from core.swallowed import note as _swallowed

EVERY = 2.0                                      # seconds between two looks
SLOW_EVERY = 3                                   # the card and the heat change slowly and are dear to ask: every third look


class _Meter:
    def __init__(self):
        self._seen = {"cpu": 0.0, "mem": 0.0, "net": 0.0, "gpu": -1.0, "tmp": -1.0}      # -1: this computer does not tell
        self._passed, self._at = self._bytes(), time.monotonic()
        threading.Thread(target=self._run, name="friday-meters", daemon=True).start()

    @staticmethod
    def _bytes() -> int:
        net = psutil.net_io_counters()
        return net.bytes_sent + net.bytes_recv if net else 0

    def _run(self) -> None:
        looks = 0
        while True:
            try:
                self._look(slow=looks % SLOW_EVERY == 0)
            except Exception as exc:             # noqa: BLE001 - the figures stay as they were
                _swallowed(exc)
            looks += 1
            time.sleep(EVERY)

    def _look(self, slow: bool) -> None:
        passed, now = self._bytes(), time.monotonic()
        seen = {**self._seen, "cpu": psutil.cpu_percent(interval=None), "mem": psutil.virtual_memory().percent,
                "net": max(passed - self._passed, 0) / max(now - self._at, 0.001) / 1024 ** 2}
        self._passed, self._at = passed, now
        if slow:
            from actions.system_monitor import _get_cpu_temp, _get_gpu_usage
            seen["gpu"], seen["tmp"] = _get_gpu_usage(), _get_cpu_temp()
        self._seen = seen                        # put in place in one go, so nobody reads half of it

    def snapshot(self) -> dict:
        return dict(self._seen)


_metrics = _Meter()
