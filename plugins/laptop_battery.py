"""Laptop pili: durum, kalan süre, öneri — ve istenirse arka planda izleme
(%20 / %10'da şarja tak, %95'te şarjdan çıkar)."""
from __future__ import annotations

import threading
import time

from plugins import _pc_kit as kit

PLUGIN = {
    "name": "laptop_battery",
    "description": (
        "Bilgisayarın/laptopun pili: 'pil kaç', 'şarj ne kadar gider', 'pili izle', 'pil uyarılarını kapat'. "
        "'pilim ne kadar yıpranmış', 'pil sağlığı' → health. action: status | health | watch | unwatch. watch açıkken %20 ve %10'da şarja takmayı, %95'te (pil ömrü için) "
        "şarjdan çıkarmayı sesli hatırlatır. Telefonun/başka cihazın pili için status_report kullan."
    ),
    "parameters": {"type": "OBJECT", "properties": {"action": {"type": "STRING", "description": "status | health | watch | unwatch"}}},
}

LEVELS_LOW = (20, 10)
LEVEL_FULL = 95
_watch = {"on": False, "thread": None, "last": None}


def advice(percent: float, plugged: bool, secsleft) -> str:
    p = round(percent)
    if plugged:
        if p >= LEVEL_FULL:
            return f"Pil %{p}, şarjda. Pil ömrü için şarjdan çıkarabilirsin."
        return f"Pil %{p}, şarj oluyor."
    left = ""
    if isinstance(secsleft, (int, float)) and 0 < secsleft < 48 * 3600:
        left = f", yaklaşık {kit.fmt_minutes(secsleft / 60)} gider"
    tip = " Şarja takmanı öneririm." if p <= LEVELS_LOW[0] else ""
    return f"Pil %{p}, şarjda değil{left}.{tip}"


def crossing(prev, cur: float, plugged: bool) -> str:
    """The warning to give when the level crosses a threshold, else ""."""
    if prev is None:
        return ""
    if not plugged:
        for lvl in LEVELS_LOW:
            if prev > lvl >= cur:
                return f"Laptopun pili %{round(cur)}'e düştü, şarja tak." if lvl == 10 else f"Laptopun pili %{round(cur)}, şarj aletini yakına al."
    elif prev < LEVEL_FULL <= cur:
        return "Laptop %95 doldu; pil ömrü için şarjdan çıkarabilirsin."
    return ""


def _wh(mwh: float) -> str:
    return f"{mwh / 1000:.1f} Wh".replace(".", ",")


def health(full: float, design: float, cycles: int = 0) -> str:
    """What is left of the battery the day it was bought."""
    if not design or not full or full > design * 1.3:
        return "Windows pilin yeni hâlindeki kapasitesini söylemiyor; sağlığı hesaplanamadı."
    left = min(100, round(full / design * 100))
    word = "çok iyi" if left >= 90 else "iyi" if left >= 75 else "yıpranmış" if left >= 50 else "ömrünün sonunda; değiştirmek gerekir"
    return f"Pil sağlığı %{left}: {word}. Yeniyken {_wh(design)} alıyordu, şimdi {_wh(full)}." + (f" {cycles} kez dolup boşalmış." if cycles else "")


def _capacity() -> tuple[float, float, int]:
    """(full now, full when new, cycles) in mWh, from Windows' own battery report."""
    import os
    import re
    import subprocess
    import sys
    import tempfile
    from pathlib import Path
    if sys.platform != "win32":
        raise OSError("pil sağlığı yalnız Windows'ta okunur")
    fd, name = tempfile.mkstemp(suffix=".xml")
    os.close(fd)
    try:
        subprocess.run(["powercfg", "/batteryreport", "/xml", "/output", name], capture_output=True, timeout=30, creationflags=0x08000000, check=True)
        text = Path(name).read_text(encoding="utf-8", errors="replace")
    finally:
        Path(name).unlink(missing_ok=True)

    def of(tag):
        m = re.search(rf"<{tag}>\s*([\d.]+)\s*</{tag}>", text)
        return float(m[1]) if m else 0.0
    return of("FullChargeCapacity"), of("DesignCapacity"), int(of("CycleCount"))


def _battery():
    return kit.battery()


def _loop(player):
    while _watch["on"]:
        try:
            b = _battery()
            if b is not None:
                msg = crossing(_watch["last"], b.percent, bool(b.power_plugged))
                if msg:
                    kit.log(player, msg)
                    kit.say_soon(msg, "laptop_battery")
                _watch["last"] = b.percent
        except Exception as exc:
            kit.out(f"[battery] {exc}")
        for _ in range(60):
            if not _watch["on"]:
                return
            time.sleep(1)


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        act = str((parameters or {}).get("action") or "status").lower()
        if act == "unwatch":
            _watch["on"] = False
            return "Pil uyarıları kapatıldı."
        b = _battery()
        if b is None:
            return "Bu bilgisayarda pil yok ya da okunamıyor (masaüstü olabilir)."
        if act == "health":
            return health(*_capacity())
        if act == "watch":
            if not _watch["on"]:
                _watch.update(on=True, last=b.percent)
                _watch["thread"] = threading.Thread(target=_loop, args=(player,), daemon=True, name="laptop-battery")
                _watch["thread"].start()
            return "Pili izliyorum: %20 ve %10'da şarja takmanı, %95'te çıkarmanı söyleyeceğim. " + advice(b.percent, bool(b.power_plugged), b.secsleft)
        return advice(b.percent, bool(b.power_plugged), b.secsleft)
    except Exception as exc:
        return f"Pil okunamadı: {exc}"
