"""Geri sayım ve kronometre: 'on dakika say', 'çay için 4 dakika', 'kaç dakika kaldı', 'sayacı iptal et', 'kronometreyi başlat'."""
from __future__ import annotations

import time

PLUGIN = {
    "name": "timers",
    "description": (
        "Geri sayım: 'on dakika say', 'makarna için 9 dakika', 'yarım saat sonra çal' → start (seconds ya da minutes, name = ne için); 'ne kadar kaldı' → list; 'sayacı iptal et' → cancel; 'çayı duraklat' → pause, 'devam ettir' → resume, '5 dakika daha ekle' → extend (minutes; eksi olursa kısaltır). "
        "Kronometre: 'kronometreyi başlat' → watch_start, 'kaç dakika oldu' → watch, 'tur al' → watch_lap, 'durdur' → watch_stop. Bilgisayar kapanıp açılsa da sürer. "
        "Belirli saat ya da günde hatırlatma için reminder, tekrarlananlar için routines."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "start | list | cancel | pause | resume | extend | watch_start | watch | watch_lap | watch_stop"},
        "minutes": {"type": "NUMBER", "description": "start: dakika"},
        "seconds": {"type": "NUMBER", "description": "start: saniye (dakikaya eklenir)"},
        "name": {"type": "STRING", "description": "Ne için: çay, makarna; cancel'da boşsa hepsi"},
    }, "required": ["action"]},
}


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
            return "\n".join(f"{t['name']}: {timers.span(timers.rest(t))} kaldı{' (duraklatıldı)' if t['left'] else ''}" for t in items) or "Çalışan sayaç yok."
        if action == "cancel":
            gone = timers.cancel(name)
            return f"İptal edildi: {', '.join(gone)}." if gone else ("Bu adla sayaç yok." if name else "Çalışan sayaç yok.")
        if action in ("pause", "resume", "extend"):
            try:
                more = float(p.get("minutes") or 0) * 60 + float(p.get("seconds") or 0)
            except (TypeError, ValueError):
                more = 0
            if action == "extend" and not 0 < abs(more) <= timers.LONGEST:
                return "Kaç dakika ekleyeyim?"
            t = timers.change(name, action, more)
            if t is None:
                items = timers.load()
                return ("Hangisi? " + ", ".join(x["name"] for x in items) + ".") if len(items) > 1 else "Duraklatılmış sayaç yok." if action == "resume" else "Çalışan sayaç yok."
            left = timers.span(timers.rest(t))
            return f"{t['name']} {'duraklatıldı; ' + left + ' duruyor' if action == 'pause' else 'sürüyor; ' + left + ' kaldı' if action == 'resume' else 'için artık ' + left + ' var'}."
        if action == "watch_start":
            timers.watch_set({"at": time.time(), "laps": []})
            return "Kronometre başladı."
        if action in ("watch", "watch_stop", "watch_lap"):
            w = timers.watch()
            if w is None:
                return "Kronometre çalışmıyor."
            gone = max(0.0, time.time() - w["at"])
            laps = list(w.get("laps") or [])
            if action == "watch_lap":
                last = gone - (laps[-1] if laps else 0)
                timers.watch_set({"at": w["at"], "laps": [*laps, gone][-200:]})
                return f"{len(laps) + 1}. tur {timers.span(last)}; toplam {timers.span(gone)}."
            if action == "watch":
                return f"{timers.span(gone)} oldu."
            timers.watch_set(None)
            each = [b - a for a, b in zip([0.0, *laps], [*laps, gone])] if laps else []
            return f"{timers.span(gone)}; kronometre durdu." + (" Turlar: " + ", ".join(timers.span(x) for x in each) + "." if each else "")
        return "start, list, cancel, pause, resume, extend, watch_start, watch, watch_lap ya da watch_stop."
    except Exception as exc:
        return f"error: sayaç: {exc}"
