"""Skydive: konuşurken bilgisayarı kullanma. "Skydive aç", "nasıl yapıldığını göster", "Skydive'ı kapat". The work is core/skydive.py."""
from __future__ import annotations

import time

PLUGIN = {
    "name": "skydive",
    "description": (
        "SKYDIVE: kullanıcı konuşurken FRIDAY aynı anda onun bilgisayarını kullanır; cümle cümle yönlendirilir, gerektiğinde düğmeyi ekranda daire içine "
        "alıp gösterir. 'Skydive aç', 'Skydive moduna geç', 'ben konuşayım sen yap' → start (aynı cümlede iş de varsa goal). 'Şunu nasıl yapacağımı ekranda "
        "göster', 'hangi düğme, daire içine al' → start ve goal = kullanıcının sözleri. 'Skydive'ı kapat' → stop. Açıkken özetler, açıklar, çevirir (cevabı ekrandaki karta yazar), yazar, çizer, boyar. Hız: speed (careful | balanced | fast). "
        "Her Skydive'da geçerli bir istek ('hep D'ye kaydet') → rule; kaldırmak → forget_rule. 'Skydive'ı sına', 'Skydive sınavı yap' → exam. Açıkken FRIDAY hiç konuşmaz ve onay istemez, kullanıcının sözü izindir; kapanınca sohbet sürer. Tek seferlik uzun bir iş için screen_agent kalır."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "start | stop | status | speed | rule | forget_rule | exam"},
        "goal": {"type": "STRING", "description": "start: varsa ilk iş, kullanıcının sözleriyle"},
        "value": {"type": "STRING", "description": "speed: careful, balanced ya da fast. rule / forget_rule: isteğin kendisi"}},
        "required": ["action"]},
}


def _parts(player) -> dict:
    """What a session needs from FRIDAY's window and voice."""
    tool = getattr(player, "run_tool", None)
    return {
        "show": lambda name, data, wait: player.skydive_ui(name, data, wait),
        "on_close": getattr(player, "skydive_closed", None),
        "log": player.write_log,
        "run_tool": tool if callable(tool) else None,
        "tools": getattr(player, "tool_catalog", None),
        "open_app": (lambda name: tool("open_app", {"app_name": name})) if callable(tool) else None,
    }


def open_now(player, goal: str = "") -> None:
    """From the tool, the shortcut or the button: open it, or give the open one the next job."""
    import platform

    from core import skydive
    fresh = not skydive.on()
    hush = getattr(player, "skydive_opened", None)
    if fresh and callable(hush):
        hush()
    s = skydive.start(goal, **_parts(player))
    if fresh and platform.system() == "Windows":
        skydive.EscTwice(s.halt, lambda: s.own_esc).watch(s.closed)


def toggle(player) -> bool:
    from core import skydive
    if skydive.stop():
        return False
    open_now(player)
    return True


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import skydive
        p = parameters or {}
        action = str(p.get("action") or "start").strip().lower()
        value = str(p.get("value") or "").strip()
        if action == "stop":
            return "Skydive kapandı." if skydive.stop() else "Skydive zaten kapalı."
        if action == "status":
            s = skydive.current()
            rules = skydive._config().get("rules") or []
            took = f" Söz bittikten sonra ilk hamle ortalama {sum(s.timings) / len(s.timings):.1f} saniye." if s and s.timings else ""
            last = skydive._config().get("exam") or {}
            took += f" Son sınav ({last['at']}): {last['text'].splitlines()[0]}." if last.get("text") else ""
            return ("Skydive açık." if s else "Skydive kapalı.") + took + (" Kalıcı istekler: " + "; ".join(rules) if rules else "")
        if action == "speed":
            name = {"dikkatli": "careful", "yavaş": "careful", "dengeli": "balanced", "normal": "balanced", "hızlı": "fast"}.get(value.lower(), value.lower())
            if name not in skydive.SPEEDS:
                return "Hız dikkatli, dengeli ya da hızlı olabilir."
            if not (skydive.on() and skydive.current().set_speed(name)):
                skydive._save(speed=name)
            return f"Skydive hızı: {skydive.SPEED_TR[name]}."
        if action == "rule":
            if not value:
                return "Hangi isteği aklımda tutayım?"
            skydive.add_rule(value)
            return f"Her Skydive'da geçerli: {value}"
        if action == "forget_rule":
            return "Kaldırdım." if skydive.drop_rule(value) else "Böyle bir kalıcı istek yok."
        if action not in ("start", "exam"):
            return "start, stop, status, speed, rule, forget_rule ya da exam."
        if player is None:
            return "Skydive bilgisayardaki FRIDAY'da çalışır."
        from core import screenact
        ok, why = screenact.available()
        if not ok:
            return f"Skydive açılamadı; fare ve klavye kullanılamıyor: {why}"
        from plugins import screen_agent
        busy = screen_agent._current["thread"]
        if busy is not None and busy.is_alive():
            return "Ekranda süren bir iş var; önce 'dur' de, sonra Skydive'ı açayım."
        if action == "exam":
            why = skydive.exam({**_parts(player), "on_close": None}, lambda text: (player.write_log("SYS: " + text.split("\n")[0]), player.show_content("Skydive sınavı", text)))
            return why or ("[STARTED] Sınav başladı: Chrome'da bir deneme sayfası açıp on dört işi gerçekten yapıyorum, bir iki dakika sürer. Fareye dokunmasın; iki kez "
                           "Esc durdurur. Kullanıcıya bunu tek cümlede söyle.")
        open_now(player, str(p.get("goal") or "").strip())
        time.sleep(0.05)
        return ("[STARTED] Skydive açıldı; kullanıcının bundan sonraki sözlerini Skydive kendisi alır ve yapar. Sen cevap verme, araç çağırma; yalnız '.' de."
                if skydive.on() else "Skydive açılamadı.")
    except Exception as exc:
        return f"Skydive açılamadı: {exc}"
