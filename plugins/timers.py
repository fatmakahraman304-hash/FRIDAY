"""Geri sayım ve kronometre: 'on dakika say', 'çay için 4 dakika', 'kaç dakika kaldı', 'sayacı iptal et', 'kronometreyi başlat'."""
from __future__ import annotations

import time

PLUGIN = {
    "name": "timers",
    "description": (
        "Geri sayım: 'on dakika say', 'makarna için 9 dakika', 'yarım saat sonra çal' → start (seconds ya da minutes, name = ne için); 'ne kadar kaldı' → list; 'sayacı iptal et' → cancel. "
        "Kronometre: 'kronometreyi başlat' → watch_start, 'kaç dakika oldu' → watch, 'durdur' → watch_stop. Bilgisayar kapanıp açılsa da sürer. "
        "Belirli saat ya da günde hatırlatma için reminder, tekrarlananlar için routines."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "start | list | cancel | watch_start | watch | watch_stop"},
        "minutes": {"type": "NUMBER", "description": "start: dakika"},
        "seconds": {"type": "NUMBER", "description": "start: saniye (dakikaya eklenir)"},
        "name": {"type": "STRING", "description": "Ne için: çay, makarna; cancel'da boşsa hepsi"},
    }, "required": ["action"]},
}
_watch = {"at": None}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import timers
        p = parameters or {}
        action, name = str(p.get("action") or "list").strip().lower(), str(p.get("name") or "").strip()
        if action == "start":
            try:
                seconds = float(p.get("minutes") or 0) * 60 + float(p.get("seconds") or 0)
            except (TypeError, ValueError):
                seconds = 0
            if not seconds > 0:                                    # also not-a-number
                return "Kaç dakika?"
            try:
                t = timers.start(seconds, name)
            except ValueError as exc:
                return f"Kuramadım: {exc}."
            from core.turkish import at
            what = timers.span(seconds) if not name else f"{t['name']}, {timers.span(seconds)}"
            return f"Başladı: {what}; {at(time.strftime('%H:%M', time.localtime(t['end'])))} çalacak."
        if action == "list":
            items = timers.load()
            return "\n".join(f"{t['name']}: {timers.span(t['end'] - time.time())} kaldı" for t in items) or "Çalışan sayaç yok."
        if action == "cancel":
            gone = timers.cancel(name)
            return f"İptal edildi: {', '.join(gone)}." if gone else ("Bu adla sayaç yok." if name else "Çalışan sayaç yok.")
        if action == "watch_start":
            _watch["at"] = time.monotonic()
            return "Kronometre başladı."
        if action in ("watch", "watch_stop"):
            if _watch["at"] is None:
                return "Kronometre çalışmıyor."
            text = f"{timers.span(time.monotonic() - _watch['at'])}{' oldu' if action == 'watch' else '; kronometre durdu'}."
            if action == "watch_stop":
                _watch["at"] = None
            return text
        return "start, list, cancel, watch_start, watch ya da watch_stop."
    except Exception as exc:
        return f"error: sayaç: {exc}"
