"""Gemini hesapları — resim için sırayla kullanılan Google hesapları.

"Gemini hesaplarını tara", "Gemini hesapları ne durumda", "Gemini'ye giriş yap",
"Gemini web'i kapat". Resimleri senin Chrome'undaki Gemini çizer
(core/gemini_web.py); bir hesabın günlük sınırı dolunca sıradakine geçilir.
"""
from core.swallowed import note as _swallowed

import threading

PLUGIN = {
    "name": "gemini_accounts",
    "description": (
        "Manage the Google accounts FRIDAY uses, one after another, to make pictures on Gemini's web "
        "page in the user's own Chrome (generate_image uses them automatically). action='status' says "
        "which accounts are ready and which reached today's limit; 'scan' finds every Google "
        "account signed in to the user's Chrome and uses them all; 'login' opens the Gemini window so "
        "the user can sign in another account (Google 'Hesap ekle'); 'hide' hides it again; "
        "'on' / 'off' turns Gemini web drawing on or off (off = the API / free painter only)."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "status | scan | login | hide | on | off"},
        },
        "required": ["action"],
    },
}


def _say(player, text):
    if player:
        try:
            player.write_log(f"FRIDAY: {text}")
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import gemini_web
        action = str((parameters or {}).get("action") or "status").strip().lower()
        if action == "status":
            return gemini_web.summary()
        if action in ("on", "off"):
            gemini_web.set_enabled(action == "on")
            return ("Resimleri yine Gemini'nin sayfasından, hesap hesap yapacağım."
                    if action == "on" else "Gemini web kapalı; resimler API ya da ücretsiz ressamla yapılacak.")
        drv = gemini_web.GeminiWeb.get()
        if action in ("login", "scan"):
            from core import chrome_bridge
            why = chrome_bridge.why_not()
            if why:
                return why
        if action == "login":
            drv.submit(drv.show_window(gemini_web.account_url(0)))
            return ("Gemini penceresini öne getirdim. Sağ üstteki profil resminden 'Başka hesap ekle' ile "
                    "diğer hesaplarına gir, bitince 'Gemini hesaplarını tara' de.")
        if action == "hide":
            drv.submit(drv.hide())
            return "Gemini penceresini gizledim."
        if action == "scan":
            def work():
                if not drv.busy.acquire(timeout=600):
                    _say(player, "Gemini penceresi meşgul; tarama yapılamadı.")
                    return
                try:
                    found = drv.call(drv.scan(), 300)
                    if found:
                        gemini_web.set_accounts(found)
                        _say(player, f"Gemini için {len(found)} hesap bulundu; sırayla kullanılacak.")
                    else:
                        _say(player, "Chrome'unda Gemini'ye girmiş hesap yok; 'Gemini'ye giriş yap' de.")
                except Exception as e:
                    _say(player, f"Gemini hesapları taranamadı: {e}")
                finally:
                    drv.busy.release()
            threading.Thread(target=work, daemon=True, name="gemini-scan").start()
            return "Chrome'daki Google hesaplarını tarıyorum; sonucu ekrana yazacağım."
        return "Bunu anlamadım; durum, tara, giriş, gizle, aç ya da kapat diyebilirsin."
    except Exception as e:
        return f"Gemini hesapları işinde hata: {e}"
