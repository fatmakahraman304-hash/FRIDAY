"""The computer's own state: a snapshot for whoever asks, and a warning when something stays too high. Nothing here starts another program."""
from __future__ import annotations

import ctypes
import platform
import threading
import time
from pathlib import Path

import psutil

from core.swallowed import note as _swallowed

_WINDOWS = platform.system() == "Windows"
_GB = 1024 ** 3
QUIET = 300                                      # seconds before the same warning is given again
PATIENCE = 3                                     # a busy processor is only worth a word when it is still busy at the third look

DEFAULT_THRESHOLDS = {"cpu": 90.0, "ram": 90.0, "temp": 85.0, "gpu": 95.0}
_WARN = {
    "cpu": "CPU usage has been critically high ({:.0f}%) for several seconds. Warn the user in their language and suggest closing heavy programs.",
    "ram": "RAM is almost full ({:.0f}%). Warn the user in their language and suggest freeing some.",
    "temp": "CPU temperature is {:.0f}°C, over what is healthy. Warn the user in their language; less load or a look at the cooling would help.",
    "gpu": "GPU load is at {:.0f}%. Tell the user in their language, in a few words.",
}


# ── the graphics card ────────────────────────────────────────────────────────
class _Load(ctypes.Structure):
    _fields_ = [("card", ctypes.c_uint), ("memory", ctypes.c_uint)]


def _by_package():
    """A function giving the card's load, through the pynvml package."""
    import pynvml                                # type: ignore
    pynvml.nvmlInit()
    card = pynvml.nvmlDeviceGetHandleByIndex(0)
    return lambda: float(pynvml.nvmlDeviceGetUtilizationRates(card).gpu)


def _by_driver():
    """The same through the library that comes with NVIDIA's own driver."""
    load, names = (ctypes.WinDLL, ("nvml", r"C:\Windows\System32\nvml.dll")) if _WINDOWS else (ctypes.CDLL, ("libnvidia-ml.so.1", "libnvidia-ml.so", "libnvidia-ml.dylib"))
    for name in names:
        try:
            driver = load(name)
            break
        except OSError:
            continue
    else:
        raise OSError("no NVIDIA driver here")
    card = ctypes.c_void_p()
    if driver.nvmlInit_v2() or driver.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(card)):
        raise OSError("the NVIDIA driver does not answer")

    def read() -> float:
        now = _Load()
        if driver.nvmlDeviceGetUtilizationRates(card, ctypes.byref(now)):
            raise OSError("the card did not say its load")
        return float(now.card)
    return read


_gpu_ways = [_by_package, _by_driver]            # what is still worth trying; a way that failed once is not tried again
_gpu_read = [None]
_gpu_lock = threading.Lock()                     # the window's meters ask from a thread of their own


def _get_gpu_usage() -> float:
    """The graphics card's load in percent, -1 when it cannot be known (no NVIDIA card)."""
    with _gpu_lock:
        while _gpu_ways:
            try:
                _gpu_read[0] = _gpu_read[0] or _gpu_ways[0]()
                return _gpu_read[0]()
            except Exception as exc:             # noqa: BLE001
                _swallowed(exc)
                _gpu_read[0] = None
                _gpu_ways.pop(0)
    return -1.0


# ── the processor's heat ─────────────────────────────────────────────────────
_CPU_SENSORS = ("coretemp", "k10temp", "cpu_thermal", "acpitz", "cpu-thermal", "zenpower", "it8688")
_board_refused = [False]


def _get_cpu_temp() -> float:
    """Degrees, -1 when the computer does not tell."""
    try:
        sensors = getattr(psutil, "sensors_temperatures", dict)()
        named = [sensors[name] for name in _CPU_SENSORS if sensors.get(name)] or [s for s in sensors.values() if s]
        if named:
            return named[0][0].current
    except Exception as exc:                     # noqa: BLE001
        _swallowed(exc)
    if _WINDOWS and not _board_refused[0]:
        try:
            import wmi                           # type: ignore
            zones = wmi.WMI(namespace="root/wmi").MSAcpi_ThermalZoneTemperature()
            if zones:
                return zones[0].CurrentTemperature / 10 - 273.15       # told in tenths of a kelvin
        except Exception as exc:                 # noqa: BLE001 - needs administrator rights: asked once
            _board_refused[0] = True
            _swallowed(exc)
    return -1.0


# ── the snapshot and the watch ───────────────────────────────────────────────
def get_system_status() -> dict:
    """Everything about the computer at this moment; what cannot be known is None."""
    from plugins._pc_kit import battery
    cpu, ram, heat, card, power = psutil.cpu_percent(interval=0.2), psutil.virtual_memory(), _get_cpu_temp(), _get_gpu_usage(), battery()
    minutes = int(time.time() - psutil.boot_time()) // 60
    try:
        disk = psutil.disk_usage(Path.home().anchor)
    except OSError:
        disk = None
    return {
        "system": f"{platform.system()} {platform.release()}", "processor": platform.processor() or platform.machine(), "cores": psutil.cpu_count(),
        "cpu_percent": round(cpu, 1), "cpu_temp_c": round(heat, 1) if heat > 0 else None, "gpu_percent": round(card, 1) if card >= 0 else None,
        "ram_percent": round(ram.percent, 1), "ram_used_gb": round(ram.used / _GB, 1), "ram_total_gb": round(ram.total / _GB, 1),
        "disk_free_gb": round(disk.free / _GB, 1) if disk else None, "disk_total_gb": round(disk.total / _GB, 1) if disk else None,
        "battery_percent": round(power.percent) if power else None, "charging": bool(power.power_plugged) if power else None,
        "uptime": f"{minutes // 60}h {minutes % 60}m", "process_count": len(psutil.pids()),
    }


class SystemMonitor:
    """Looks each time `check` is called and gives one [SYSTEM_ALERT] text, or None. It lives as long as the app, so a new connection does not repeat a warning."""

    def __init__(self, thresholds: dict | None = None):
        self.thresholds = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
        self._told: dict[str, float] = {}
        self._busy = 0

    def _due(self, what: str) -> bool:
        return time.monotonic() - self._told.get(what, float("-inf")) > QUIET

    def check(self) -> str | None:
        try:
            now = {"cpu": psutil.cpu_percent(interval=None), "ram": psutil.virtual_memory().percent, "temp": _get_cpu_temp(), "gpu": _get_gpu_usage()}
        except Exception as exc:                 # noqa: BLE001
            _swallowed(exc)
            return None
        high = [what for what, value in now.items() if value >= max(self.thresholds[what], 0)]
        self._busy = self._busy + 1 if "cpu" in high else 0
        alerts = [what for what in high if self._due(what) and (what != "cpu" or self._busy >= PATIENCE)]
        for what in alerts:
            self._told[what] = time.monotonic()
        if "cpu" in alerts:
            self._busy = 0
        return " ".join(f"[SYSTEM_ALERT] {_WARN[what].format(now[what])}" for what in alerts) or None
