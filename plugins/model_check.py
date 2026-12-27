"""Zekâ sınavı ve modellerin durumu: hangi model cevap veriyor, ne kadar sürede, hangisi dinleniyor. The work is core/model_watch.py."""
from __future__ import annotations

import threading
import time

PLUGIN = {
    "name": "model_check",
    "description": (
        "FRIDAY'in arka planda düşünen modelleri (sesi değil; ses için hearing). 'hangi model çalışıyor', 'modeller ne durumda', 'neden yavaşsın', 'kotan bitti mi' → status. "
        "'zekâ sınavı yap', 'modelleri dene', 'en iyi modeli bul' → test: her model aynı beş soruyu cevaplar (her birinden bir hak gider, iki üç dakika sürer), sonra en iyisi öne geçer. "
        "'yeni model var mı' → news. Sınavı bırakmak → stop; FRIDAY'in kendi sırasına dönmek → reset."
    ),
    "parameters": {"type": "OBJECT", "properties": {"action": {"type": "STRING", "description": "status | test | news | stop | reset"}}, "required": ["action"]},
}
_job: dict = {"thread": None, "stop": None}


def _busy() -> bool:
    return _job["thread"] is not None and _job["thread"].is_alive()


def _exam(player, halt) -> None:
    from core import model_watch as mw
    show = getattr(player, "show_content", None) or (lambda *_a: None)
    say = getattr(player, "request_say", None) or (lambda *_a: None)
    try:
        got = mw.exam(lambda t: show("Zekâ sınavı", f"Aynı beş soruyu cevaplıyor…\n\n{t}"), stop=halt)
        if got.get("stopped"):
            show("Zekâ sınavı", "Durdurdun; bir şey değiştirmedim.")
            return
        text = mw.report(got)
        if got["fast"]:
            head = f"En doğru cevaplayan {mw.say(got['smart'][0])}, hızlı işlerde {mw.say(got['fast'][0])} önde. Sırayı buna göre değiştirdim."
        else:
            head = "Hiçbir model sınavı geçecek kadar cevap vermedi; sırayı değiştirmedim."
        mw.keep_order(got, f"{head}\n{text}")
        show("Zekâ sınavı", f"{head}\n\n{text or 'Hiç model yok: Ayarlar → Zekâ → Beyinler.'}")
        say(f"[Zekâ sınavı bitti, kullanıcıya tek cümleyle söyle] {head}")
    except Exception as exc:                             # noqa: BLE001 - a thread of its own: said, not lost
        print(f"[Modeller] sınav: {type(exc).__name__}: {exc}")
        show("Zekâ sınavı", f"Sınav olmadı ({type(exc).__name__}); bir şey değiştirmedim.")


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import gemini, model_watch as mw
        from memory.config_manager import get_plugin_config
        action = str((parameters or {}).get("action") or "status").strip().lower()
        if action == "status":
            last = get_plugin_config(mw.NS).get("exam") or {}
            rows = mw.lines()
            return ("\n".join(rows) if rows else "Açıldığından beri arka planda bir modele soru sorulmadı.") + (f"\nSon zekâ sınavı ({last['at']}): {str(last['text']).splitlines()[0]}" if last.get("text") else "")
        if action == "stop":
            if not _busy():
                return "Süren bir zekâ sınavı yok."
            _job["stop"].set()
            return "Zekâ sınavını durdurdum."
        if action == "reset":
            mw.keep_order(None)
            return "Modeller FRIDAY'in kendi sırasına döndü."
        if action == "news":
            if not gemini.api_key():
                return "Gemini anahtarı yok; Ayarlar → Zekâ → Beyinler'den eklenir."
            before = time.time()
            fresh = mw.refresh(force=True)
            if mw._known["listed"] < before - 5:
                return "Google'ın model listesine ulaşamadım."
            extra = [m for m in mw.ladder(gemini.SMART, gemini._LADDERS[gemini.SMART]) if m not in gemini._LADDERS[gemini.SMART]]
            return (f"Yeni model var: {', '.join(fresh or extra)}. Yedeklerde; zekâ sınavı yaparsan yeri belli olur." if fresh or extra else "Yeni model yok; bildiklerimin hepsi güncel.")
        if action != "test":
            return "status, test, news, stop ya da reset."
        if _busy():
            return "Zekâ sınavı zaten sürüyor."
        halt = threading.Event()
        _job.update(thread=threading.Thread(target=_exam, args=(player, halt), daemon=True, name="friday-model-exam"), stop=halt)
        _job["thread"].start()
        return "[STARTED] Zekâ sınavı başladı; her model aynı beş soruyu cevaplıyor. İki üç dakika sürer, sonucu söylerim."
    except Exception as exc:                             # noqa: BLE001 - a tool answers in words
        return f"Modellerin durumuna bakamadım: {type(exc).__name__}"
