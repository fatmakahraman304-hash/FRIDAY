"""
"Acil dur": one sentence stops everything, and nothing starts again until the user says so.

"Dur" ends the job that is running. This is the stronger one, for when something is going wrong: running work is stopped, waiting
questions are answered with no, and from then on every tool that would change something is refused, whoever asks for it — the
conversation, an agent in the middle of a task, a routine, a phone. Looking things up still works.

It is lifted only by the user's own words (hear), never by a tool call: the model, a web page or a schedule cannot switch it off.
It is kept on disk, so closing and opening FRIDAY does not lift it either.
"""
from __future__ import annotations

import re
import threading
import time

from core.swallowed import note as _swallowed

ON = re.compile(r"(acil dur|acil durdur|acil olarak dur|her ?seyi durdur|hepsini durdur|her ?seyi (?:kes|birak)|hepsini (?:kes|birak)|her ?seyi birak dur|ne yapiyorsan dur|butun isleri durdur|emergency stop|stop everything)")
OFF = re.compile(r"(kilidi (kaldir|ac)|acil durdurmayi (kaldir|bitir|kapat)|acil duru (kaldir|bitir|kapat)|calismaya devam et|devam edebilirsin|"
                 r"tekrar calisabilirsin|resume work)")
_POLITE = r"(hey |hadi |tamam |peki |simdi )*(friday |jarvis )?"
OPEN_WHILE_HELD = {"job_control", "save_memory", "recall_memory", "capabilities", "work_status", "status_report", "voice_volume", "shutdown_friday"}
_lock = threading.RLock()
_state: dict | None = None


def _path():
    from core.identity import data_home
    return data_home() / "hold.json"


def _load() -> dict:
    global _state
    with _lock:
        if _state is None:
            from core import statefile
            _state = statefile.read(_path(), {}, {"on": statefile.Maybe(None), "at": 0.0, "why": ""})
        return _state


def on() -> bool:
    return bool(_load().get("on"))


def _set(value: bool, why: str = "") -> None:
    global _state
    with _lock:
        _state = {"on": value, "at": time.time(), "why": why[:120]}           # in force even if the disk refuses
        from core import statefile
        if not statefile.write(_path(), _state):
            print("[Acil dur] kilit diske yazılamadı")


def refuse(name: str, args: dict | None = None) -> str:
    """'' when this tool may run now; otherwise what to tell whoever asked."""
    if not on():
        return ""
    from core import audit_mode, intent
    ends = name == "whatsapp_call" and str((args or {}).get("action") or "").strip().lower() in ("hangup", "decline", "calls_off", "take")
    if ends or name in OPEN_WHILE_HELD or intent.is_read_only(name, args) or audit_mode.on_audit_thread():
        return ""
    return ("NOT EXECUTED: the user said 'acil dur'; everything that changes something is held. Do not look for another way. Tell them in one "
            "sentence that it is held and that it opens when they say 'çalışmaya devam et'.")


def _said(text: str, what: re.Pattern) -> bool:
    from core.intent import _norm
    words = " ".join(re.sub(r"[.,!?…;:]+", " ", _norm(text)).split())
    one = _POLITE + r"(?:dur )*" + what.pattern + r"( (?:dur|friday|jarvis|lutfen|hemen|artik|simdi))*"      # said again and again in a fright: "dur dur acil dur acil dur"
    return bool(re.fullmatch(rf"{one}(?: {one})*", words))


def asked(text: str) -> bool:
    """Do these words ask for the stop?"""
    return _said(text, ON)


def hear(text: str) -> str:
    """The user's own words, before anything else is made of them: 'held', 'released' or ''."""
    if _said(text, ON):
        engage(text)
        return "held"
    if on() and _said(text, OFF):
        release()
        return "released"
    return ""


_show = None                                                    # main.py: a line on this computer's screen


def bind(show) -> None:
    global _show
    _show = show


def from_afar(on_: bool) -> str:
    """The owner's own words on another device ("acil dur" to the phone while the laptop works at home): the same stop and the same end.
    Reached only from the page that heard him (core/phone_panel.py), never by a model's tool call. Returns what the phone says."""
    was = on()
    if on_:
        stopped = engage("telefondan")
        said = "Laptopta her şey durdu" + (": " + ", ".join(stopped[:4]) if stopped else "") + ". 'Çalışmaya devam et' diyene kadar yeni iş başlamaz."
    else:
        release()
        said = "Laptopta kilit kalktı; çalışmaya devam ediyorum." if was else "Laptopta zaten kilit yoktu."
    if _show and was != on_:
        try:
            _show("ACİL DUR — telefondan söylendi; süren işler durduruldu." if on_ else "Acil dur telefondan kaldırıldı; çalışmaya devam ediyorum.")
        except Exception as exc:
            _swallowed(exc)
    return said


def engage(why: str = "") -> list[str]:
    """Hold first, then stop what is running. Every part is tried, whatever happens to the one before it."""
    _set(True, why)
    stopped: list[str] = []

    def jobs():
        from core import jobs as j
        stopped.extend(j.cancel(""))

    def tasks():
        from core.tasks import desktop
        eng = desktop.engine()
        if eng is not None:
            stopped.extend(f"arka plan görevi '{t}'" for t in eng.pause())

    def web():
        from plugins import web_agent
        if web_agent._state["running"]:
            stopped.append("web görevi")
        web_agent._stop.set()

    def code():
        from actions import dev_agent
        if dev_agent.request_code_agent_cancel():
            stopped.append("kodlama ajanı")

    def question():
        from core import confirm
        if confirm.reject():
            stopped.append("ekrandaki soru (hayır sayıldı)")

    def servers():
        from core import mcp_client
        mcp_client.close_all()
    def watching():
        from core import demonstration
        if demonstration.on():
            demonstration.stop()
            demonstration.clear()
            stopped.append("izleme (kaydedilmedi)")

    def whatsapp():
        import sys
        chat = sys.modules.get("core.whatsapp_chat")            # never used in this session: nothing to stop
        for me in list(chat._all.values()) if chat else ():
            live = [j for j in me.jobs if j["state"] == chat.ACTIVE]
            if live:                                            # they look at on() themselves before every message
                stopped.append(f"{me.app} yazışması (" + ", ".join(j["name"] for j in live[:3]) + ")")

    def call():
        import sys
        desk = getattr(sys.modules.get("core.whatsapp_call"), "_one", None)
        talk = desk.talk if desk else None
        if talk is not None and not talk.handed:                 # one the owner has taken over is his own
            talk.end("'acil dur' dedin")
            stopped.append(f"WhatsApp araması ({talk.person})")

    def flying():
        import sys
        sky = sys.modules.get("core.skydive")
        if sky and sky.on():                                     # it stays open; its work stops, and nothing starts while held
            busy = sky.current().busy
            sky.current().halt()
            if busy:
                stopped.append("Skydive'daki iş")

    def projector():
        import sys
        dev = sys.modules.get("plugins.android_device")
        agent, thread = (dev._agent["agent"], dev._agent["thread"]) if dev else (None, None)
        if agent is not None and thread is not None and thread.is_alive():
            agent.stop()
            stopped.append("projeksiyondaki iş")

    def debate():
        import sys
        for room in list(getattr(sys.modules.get("core.debate"), "_rooms", ())):
            if room.busy:
                room.stop()
                stopped.append("tartışma")

    def chats():
        import sys
        talk = sys.modules.get("plugins.ai_chat")
        if talk and talk._busy:                                  # web_chats.ask looks at on() before every message
            stopped.append("başka yapay zekâyla yazışma (gelen cevaptan sonra)")
    for part in (watching, jobs, tasks, web, code, question, servers, whatsapp, call, flying, projector, debate, chats):
        try:
            part()
        except Exception as exc:
            _swallowed(exc)
    return stopped


def release() -> None:
    _set(False)
    try:
        from core.tasks import desktop
        eng = desktop.engine()
        if eng is not None:
            eng.wake()
    except Exception as exc:
        _swallowed(exc)
