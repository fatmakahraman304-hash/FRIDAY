"""Learn a new skill: when FRIDAY cannot do something, its coding model writes a tool — and the
tool runs only inside the plugin sandbox, and only after the user has approved it.

Flow (core/sandbox/learned.py does the work)
  1. The model has no tool for the request and calls learn_new_skill(request=…).
  2. generate: the coding model writes ONE sandbox tool from the sandbox guide — not into
     FRIDAY's folder, and nothing of it is run while it is written (no tests, no import).
  3. inspect + validate: read without running — standard library only, nothing of FRIDAY,
     permissions that can be given. A failing file goes back to the model, then is dropped.
  4. The tool waits in the user plugin store, UNAPPROVED. FRIDAY's window shows the user what it
     is, who wrote it, what it asks for and its risks; only a click on "Onayla" approves it
     (the conversation model has no way to approve anything).
  5. Approved: the plugins are reloaded and FRIDAY says "Az önce dediğiniz şeyi yapamıyordum ama
     şimdi yapabiliyorum" — then does it, in the sandbox. Refused: the tool stays unapproved
     (the plugin manager can approve or delete it later).
  Learning the same skill again is an update: a new version, a new approval.
"""
from __future__ import annotations

import re
import threading
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGINS = ROOT / "plugins"

PLUGIN = {
    "name": "learn_new_skill",
    "description": (
        "Teach FRIDAY a new ability. Call this when the user asks for something that NONE of "
        "your tools can do, or a tool answered that the feature does not exist — instead of "
        "saying you can't. FRIDAY's coding model writes a small sandboxed tool for it; the user "
        "sees it in FRIDAY's window and approves it with a click; then FRIDAY tells the user 'Az "
        "önce dediğiniz şeyi yapamıyordum ama şimdi yapabiliyorum' and does it. Learned tools have "
        "no file system, network or computer control of their own — only what the user grants. "
        "Before calling, say one short sentence that you can't do it yet and are teaching yourself. "
        "Pass the same skill name again to update a learned tool. Do NOT use it when an existing "
        "tool can do the job, for questions you can simply answer, or for anything harmful, "
        "illegal, spying on people or bypassing security."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "request": {"type": "STRING", "description": "what the user asked, in their own words"},
            "skill": {"type": "STRING", "description": "short name for the new tool, e.g. 'doviz_alarmi'"},
        },
        "required": ["request"],
    },
}

_busy = threading.Lock()
_TR = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def slug(text: str) -> str:
    text = unicodedata.normalize("NFKC", str(text or "")).translate(_TR).lower()
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    text = re.sub(r"^[^a-z]+", "", text)[:40].strip("_")
    return text or "yeni_yetenek"


def _taken(name: str) -> bool:
    from core.sandbox import manager
    return (PLUGINS / f"{name}.py").exists() or (manager.root() / f"{name}.py").exists()


def free_name(base: str) -> str:
    name, n = base, 2
    while _taken(name):
        name, n = f"{base}_{n}", n + 1
    return name


def _say(player, text: str) -> None:
    if callable(getattr(player, "write_log", None)):
        player.write_log("SYS: " + text.split("]", 1)[-1].strip()[:200])
    if callable(getattr(player, "request_say", None)):
        player.request_say(text)


def finish(name: str, request: str, src: str, problems: list, agent: str, player) -> str:
    """After generation: store the tool unapproved and ask the user. Returns what was decided."""
    from core.sandbox import learned, manager
    if problems or not src.strip():
        why = "; ".join(problems)[:200] or "kod yazılmadı"
        _say(player, f"[LEARN_SKILL_FAILED] Kullanıcının '{request}' isteği için yeni araç yazılamadı: {why}. "
                     "Bunu bir cümlede dürüstçe söyle; başka bir yol öner.")
        return why
    try:
        learned.install(src, request, agent)
        info = learned.report(name)
    except Exception as exc:
        _say(player, f"[LEARN_SKILL_FAILED] Yeni araç kaydedilemedi ({type(exc).__name__}). Dürüstçe söyle.")
        return str(exc)
    if info.get("problem"):
        _say(player, f"[LEARN_SKILL_FAILED] Yazılan araç onaya sunulamaz: {info['problem'][:200]}. Dürüstçe söyle.")
        return info["problem"]
    ask = getattr(player, "request_tool_approval", None)
    if not callable(ask):
        _say(player, f"[LEARNED_SKILL_WAITING] '{name}' aracı yazıldı ama onay bekliyor; onay yalnız bilgisayardaki "
                     "FRIDAY penceresinde verilebilir. Kullanıcıya bunu bir cümlede söyle.")
        return "onay bekliyor"

    def decided(approved: bool) -> None:
        if not approved:
            _say(player, f"[LEARNED_SKILL_DECLINED] Kullanıcı '{name}' aracını onaylamadı; araç çalıştırılmadı. "
                         "Bunu kabul et, bir cümlede söyle.")
            return
        try:
            manager.approve(name, info["sha256"], getattr(player, "reserved_tool_names", lambda: set())())
        except Exception as exc:
            _say(player, f"[LEARN_SKILL_FAILED] Onay kaydedilemedi ({str(exc)[:120]}).")
            return
        announce = (f"[LEARNED_SKILL] '{name}' adlı yeni aracın onaylandı ve hazır. Kullanıcıya tam olarak şunu söyle: "
                    f"'Az önce dediğiniz şeyi yapamıyordum ama şimdi yapabiliyorum.' Sonra '{request}' isteğini "
                    f"{name} aracıyla hemen yap.")
        reload = getattr(player, "reload_plugins", None)
        if callable(getattr(player, "write_log", None)):
            player.write_log(f"SYS: ✅ Yeni araç onaylandı (sandbox'ta çalışır): {name}")
        if callable(reload):
            reload(announce)
        else:
            _say(player, announce)
    _say(player, f"[LEARNED_SKILL_PENDING] '{name}' aracı yazıldı. Kullanıcıya bir cümlede söyle: araç hazır, "
                 "ekrandaki pencerede ne yapacağına ve izinlerine bakıp onaylarsa çalışacak.")
    ask(info, decided)
    return ""


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        p = dict(parameters or {})
        request = str(p.get("request") or "").strip()
        if not request:
            return "Ne öğrenmem gerektiğini söyle."
        if player is None:
            return "Yeni yetenek öğrenme masaüstündeki FRIDAY'da çalışır."
        from core.sandbox import host, learned, manager
        ok, how = host.isolation()
        if not ok:
            return (f"Bu bilgisayarda araç yalıtımı yok ({how}); öğrenilen araçlar yalnız sandbox'ta çalışabildiği "
                    "için yeni araç yazmıyorum.")
        if not _busy.acquire(blocking=False):
            return "Şu anda zaten yeni bir yetenek öğreniyorum; bitince bunu da yaparım."
        base = slug(p.get("skill") or request)
        update = learned.is_learned(base)                   # the same skill again: a new version
        name = base if update else free_name(base)
        previous = ""
        if update:
            try:
                previous = (manager.root() / f"{name}.py").read_text(encoding="utf-8")
            except OSError:
                previous = ""

        def work():
            try:
                src, problems, agent = learned.generate(request, name, previous)
                finish(name, request, src, problems, agent, player)
            except Exception as exc:
                _say(player, f"[LEARN_SKILL_FAILED] Yeni araç yazılamadı ({type(exc).__name__}).")
            finally:
                if _busy.locked():
                    _busy.release()
        threading.Thread(target=work, daemon=True, name="friday-learn-skill").start()
        verb = "güncelliyorum" if update else "yazıyorum"
        return (f"[STARTED] Bunu henüz yapamıyorum; '{name}' aracını {verb}. Hazır olunca ekranda onayına sunacağım. "
                "Kullanıcıya bir cümlede söyle: şu an yapamıyorsun, kendine öğretiyorsun, hazır olunca onay isteyeceksin.")
    except Exception as exc:
        if _busy.locked():
            _busy.release()
        return f"Yeni yetenek öğrenme başlatılamadı: {exc}"
