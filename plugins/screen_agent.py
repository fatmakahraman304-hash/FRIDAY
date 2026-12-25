"""Ekran ajanı: FRIDAY uses the whole laptop by herself — mouse, keyboard,
looking at the screen — until the job is done (core/screen_agent.py)."""
from __future__ import annotations

import threading
import time

from core import outcome

PLUGIN = {
    "name": "screen_agent",
    "description": (
        "FRIDAY uses the computer BY HERSELF like a person, fluidly (a live screen stream, chains of "
        "up to 8 moves per look, a gliding cursor): plans, looks at the screen, moves the "
        "mouse, clicks, types, scrolls, opens apps and websites, switches windows — step after "
        "step — until the goal is done, and reports what she found. Use it for any multi-step "
        "job in any program or website on this laptop: 'Chrome'da X'i bul', 'Not Defteri'ni aç ve "
        "şunu yaz', 'ayarlardan Bluetooth'u aç', 'YouTube'da X'i aç', 'bilgisayarımı kendin "
        "kullan'. action=start with goal = the user's words; action=stop for 'dur', 'bırak', "
        "'yeter'; action=resume for 'devam', 'devam et' after it stopped (password typed, "
        "decision made, mouse released); action=status for 'ne yapıyorsun'. Single quick actions "
        "(open one app, close one app, volume) keep their own tools. It asks on the HUD before "
        "anything that sends, buys, deletes, installs or changes a setting, never types "
        "passwords or card numbers, and lets go the moment the user moves the mouse."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "start (default) | stop | resume | status"},
            "goal": {"type": "STRING", "description": "start: what to do, in the user's words"},
        },
        "required": [],
    },
}

_lock = threading.Lock()
_current = {"agent": None, "thread": None, "last": "", "previous": None}


def _say(player, text):
    say = getattr(player, "request_say", None)
    if callable(say):
        say(text)


def _call(player, name, *args, **kw):
    fn = getattr(player, name, None)
    if callable(fn):
        try:
            return fn(*args, **kw)
        except Exception:
            return None


def _events(player):
    def on(kind, data):
        if kind == "plan":
            _call(player, "write_log", "SYS: 🖱 Ekran ajanı planı: " + " → ".join(data["plan"]))
        elif kind == "step":
            plan, prog = data.get("plan") or [], data.get("progress") or 0
            where = f"{prog}/{len(plan)} · " if plan and prog else ""
            _current["last"] = f"{data['n']}. hamle: {data['thought']}"
            _call(player, "write_log", f"SYS: 🖱 Ekran ajanı · {data['n']} · {data['action']} — {data['thought'][:140]}")
            _call(player, "show_hud", {"id": "screen-agent", "kind": "action", "title": "EKRAN AJANI", "icon": "🖱",
                                       "detail": f"{data['n']}. hamle · {data['thought'][:90]}", "state": "running"})
            _call(player, "agent_overlay", "status", {"text": f"FRIDAY · {where}{data['thought'][:90]}",
                                                      "plan": plan, "progress": prog})
        elif kind == "confirm":
            _call(player, "write_log", f"SYS: Ekran ajanı onay bekliyor: {data['what']}")
        elif kind == "end":
            ok = data["status"] == "done"
            _call(player, "show_hud", {"id": "screen-agent", "kind": "action", "title": "EKRAN AJANI", "icon": "🖱",
                                       "detail": data["summary"][:110], "state": "done" if ok else "failed"})
    return on


def _confirm_with_window(player):
    """The HUD question is in FRIDAY's window — bring it back for the answer."""
    from core import screen_agent as sa

    def ask(title, detail):
        _call(player, "agent_overlay", "status", {"text": "Onayın gerekiyor — FRIDAY penceresine bak",
                                                  "sub": title})
        _call(player, "step_aside", False)
        try:
            return sa.hud_confirm(title, detail)
        finally:
            _call(player, "step_aside", True)
            time.sleep(0.5)
    return ask


def _start(player, goal, history=None, plan=None) -> str:
    from core import screen_agent as sa
    run_tool = getattr(player, "run_tool", None)
    open_app = (lambda name: run_tool("open_app", {"app_name": name})) if callable(run_tool) else None
    agent = sa.ScreenAgent(
        goal, confirm=_confirm_with_window(player), open_app=open_app, on_event=_events(player),
        history=history, plan=plan,
        before_act=lambda: _call(player, "agent_overlay", "hide", {}, wait=0.4),
        after_act=lambda kind: _call(player, "agent_overlay", "ring", {"kind": kind}))

    def work():
        _call(player, "step_aside", True)
        result = None
        try:
            time.sleep(0.7)                       # let FRIDAY's window get out of the way
            agent._remember_mouse()
            result = agent.run()
        finally:
            _call(player, "agent_overlay", "hide", {})
            if result is None or result.status != "done":
                _call(player, "step_aside", False)        # needs the user: FRIDAY comes back
        if result is None:
            return
        if result.status == "done":
            # The finished work stays in front; the result unfolds over it as a HUD page.
            _call(player, "agent_overlay", "card", {"card": {
                "head": "TAMAMLANDI", "app": goal[:60], "window": result.summary[:120],
                "detail": f"{len(result.steps)} hamle", "seconds": 8.0}})
        _current["previous"] = (goal, result.steps, result.plan) if result.status in (
            "stopped", "asked", "limit") else None
        word = {"done": "bitti", "failed": "yapılamadı", "stopped": "durdu",
                "asked": "senin kararın gerekiyor", "limit": "yarım kaldı"}[result.status]
        again = " İstersen 'devam' de, kaldığım yerden sürdürürüm." if _current["previous"] else ""
        _say(player, f"[SCREEN_AGENT_DONE] Ekran işi {word} ({len(result.steps)} hamle): "
                     f"{outcome.untrusted('screen', result.summary)}{again} | Kullanıcıya bunu bir iki Türkçe cümleyle söyle; "
                     f"bulduğun bir bilgi varsa onu söyle.")

    with _lock:
        _current["agent"] = agent
        _current["thread"] = threading.Thread(target=work, daemon=True, name="friday-screen-agent")
        _current["thread"].start()
    return ("[STARTED] Bilgisayarı kendim kullanarak yapıyorum; FRIDAY penceresi küçülecek, ekranın "
            "üstünde ne yaptığım yazacak. Fareyi oynatırsan ya da 'dur' dersen bırakırım. "
            "Kullanıcıya bunu bir cümlede söyle.")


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
        if player is None:
            return "Ekran ajanı masaüstündeki FRIDAY'da çalışır."
        if busy:
            return "Zaten ekranda bir iş yapıyorum; önce 'dur' de ya da bitmesini bekle."
        if action == "resume":
            prev = _current["previous"]
            if not prev:
                return "Sürdürülecek yarım bir ekran işi yok."
            goal, steps, plan = prev
            return _start(player, goal, history=steps, plan=plan)
        if action != "start":
            return "start, stop, resume ya da status."
        goal = str(p.get("goal") or "").strip()
        if not goal:
            return "Ekranda ne yapmamı istediğini söyle."
        return _start(player, goal)
    except Exception as exc:
        return f"Ekran ajanı başlatılamadı: {exc}"
