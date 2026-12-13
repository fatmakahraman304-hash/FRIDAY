"""Ekran ajanı: FRIDAY uses the whole laptop by herself — mouse, keyboard,
looking at the screen — until the job is done (core/screen_agent.py)."""
from __future__ import annotations

import threading

PLUGIN = {
    "name": "screen_agent",
    "description": (
        "FRIDAY uses the computer BY HERSELF like a person: looks at the screen, moves the "
        "mouse, clicks, types, scrolls, opens apps — step after step — until the goal is done. "
        "Use it for any multi-step job in any program or website on this laptop: 'Chrome'da X'i "
        "bul', 'Not Defteri'ni aç ve şunu yaz', 'ayarlardan Bluetooth'u aç', 'şu klasördeki "
        "dosyayı aç', 'YouTube'da X'i aç ve oynat', 'bilgisayarımı kendin kullan'. "
        "action=start with goal = the user's request in their words; action=stop when they say "
        "'dur', 'bırak', 'yeter'; action=status for 'ne yapıyorsun'. Single quick actions (open "
        "one app, close one app, change volume) keep their own tools. The agent asks on the HUD "
        "before anything that sends, buys, deletes, installs or changes a setting, never types "
        "passwords or card numbers, and stops the moment the user moves the mouse."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "start (default) | stop | status"},
            "goal": {"type": "STRING", "description": "start: what to do, in the user's words"},
        },
        "required": [],
    },
}

_lock = threading.Lock()
_current = {"agent": None, "thread": None, "last": ""}


def _say(player, text):
    say = getattr(player, "request_say", None)
    if callable(say):
        say(text)


def _events(player):
    def on(kind, data):
        log = getattr(player, "write_log", None)
        hud = getattr(player, "show_hud", None)
        if kind == "step":
            _current["last"] = f"Adım {data['n']}: {data['thought']}"
            if callable(log):
                log(f"SYS: 🖱 Ekran ajanı · adım {data['n']} · {data['action']} — {data['thought'][:140]}")
            if callable(hud):
                hud({"id": "screen-agent", "kind": "action", "title": "EKRAN AJANI", "icon": "🖱",
                     "detail": f"{data['n']}. adım · {data['thought'][:90]}", "state": "running"})
        elif kind == "confirm" and callable(log):
            log(f"SYS: Ekran ajanı onay bekliyor: {data['what']}")
        elif kind == "end" and callable(hud):
            ok = data["status"] == "done"
            hud({"id": "screen-agent", "kind": "action", "title": "EKRAN AJANI", "icon": "🖱",
                 "detail": data["summary"][:110], "state": "done" if ok else "failed"})
    return on


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        p = dict(parameters or {})
        action = str(p.get("action") or "start").strip().lower()
        agent = _current["agent"]
        busy = _current["thread"] is not None and _current["thread"].is_alive()
        if action == "stop":
            if busy and agent is not None:
                agent.stop()
                return "Durduruyorum; fareyi bırakıyorum."
            return "Şu an ekranda çalışan bir işim yok."
        if action == "status":
            return (f"Ekranda çalışıyorum. {_current['last']}" if busy
                    else "Şu an ekranda çalışmıyorum.")
        goal = str(p.get("goal") or "").strip()
        if not goal:
            return "Ekranda ne yapmamı istediğini söyle."
        if player is None:
            return "Ekran ajanı masaüstündeki FRIDAY'da çalışır."
        if busy:
            return "Zaten ekranda bir iş yapıyorum; önce 'dur' de ya da bitmesini bekle."
        from core import screen_agent as sa
        run_tool = getattr(player, "run_tool", None)
        open_app = (lambda name: run_tool("open_app", {"app_name": name})) if callable(run_tool) else None
        agent = sa.ScreenAgent(goal, confirm=sa.hud_confirm, open_app=open_app, on_event=_events(player))

        def work():
            aside = getattr(player, "step_aside", None)
            if callable(aside):
                aside(True)
            try:
                import time
                time.sleep(0.6)                   # let FRIDAY's window get out of the way
                agent._remember_mouse()
                result = agent.run()
            finally:
                if callable(aside):
                    aside(False)
            word = {"done": "bitti", "failed": "yapılamadı", "stopped": "durduruldu",
                    "asked": "senin kararın gerekiyor", "limit": "yarım kaldı"}[result.status]
            _say(player, f"[SCREEN_AGENT_DONE] Ekran işi {word} ({len(result.steps)} adım): "
                         f"{result.summary} | Kullanıcıya bunu bir iki Türkçe cümleyle söyle.")

        with _lock:
            _current["agent"] = agent
            _current["thread"] = threading.Thread(target=work, daemon=True, name="friday-screen-agent")
            _current["thread"].start()
        return ("[STARTED] Bilgisayarı kendim kullanarak yapıyorum; FRIDAY penceresi küçülecek. "
                "Fareyi oynatırsan ya da 'dur' dersen bırakırım. Kullanıcıya bunu bir cümlede söyle.")
    except Exception as exc:
        return f"Ekran ajanı başlatılamadı: {exc}"
