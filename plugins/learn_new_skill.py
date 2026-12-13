"""Learn a new skill: when FRIDAY cannot do something, the coding agent writes
the tool, FRIDAY loads it and says "Az önce dediğiniz şeyi yapamıyordum ama
şimdi yapabiliyorum".

Flow
  1. The model has no tool for the request (or a tool said the feature does
     not exist) and calls learn_new_skill(request=…).
  2. The coding agent (actions/dev_agent, mode improve) is given FRIDAY's own
     folder and asked to add ONE new plugin, plugins/<skill>.py, following
     AGENTS.md — plus a small test. It runs in the background, on the free
     coding models, with progress on screen.
  3. When the job ends the new file is checked: it must exist, compile, load
     through the plugin loader and declare its tool. Only then are the plugins
     reloaded and the session rebuilt (the conversation is kept), and FRIDAY
     tells the user it can do it now — and does it.
  4. If the agent failed or the file does not load, FRIDAY says so honestly
     and the half-made file is removed so it can never break the app.
"""
from __future__ import annotations

import ast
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
        "saying you can't. The coding agent writes a new tool for it in the background; when "
        "it is ready FRIDAY loads it and tells the user 'Az önce dediğiniz şeyi yapamıyordum "
        "ama şimdi yapabiliyorum' and then does it. Before calling, say one short sentence "
        "that you can't do it yet and are teaching yourself. Do NOT use it when an existing "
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


def free_name(base: str) -> str:
    name, n = base, 2
    while (PLUGINS / f"{name}.py").exists():
        name, n = f"{base}_{n}", n + 1
    return name


def instruction_for(request: str, name: str) -> str:
    return (
        f"FRIDAY (this project) cannot yet do what the user asked: \"{request}\".\n"
        f"Add exactly ONE new plugin file: plugins/{name}.py, with PLUGIN['name'] = '{name}', "
        f"that does it. Follow AGENTS.md strictly: a PLUGIN dict and run(parameters, player=None, "
        f"session_memory=None) -> short Turkish string; run() never raises and returns within a "
        f"few seconds (slow work on a thread, results through player methods); no Qt widgets in "
        f"the plugin; models only through core.gemini; settings through memory/config_manager.py; "
        f"only libraries already in requirements.txt. The PLUGIN description must say clearly "
        f"when to use the tool. Also add tests/test_{name}.py with a few unittest checks that run "
        f"without network or hardware. Do NOT modify or delete any other file. Nothing harmful, "
        f"no spying, no bypassing security; if the request needs that, write nothing.")


def validate(name: str) -> str:
    """'' when plugins/<name>.py is a loadable FRIDAY tool, else why not."""
    path = PLUGINS / f"{name}.py"
    if not path.is_file():
        return "kod ajanı yeni aracı yazmadı"
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError, OSError) as exc:
        return f"yazılan kod derlenmiyor ({type(exc).__name__})"
    names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    has_plugin = any(isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "PLUGIN" for t in n.targets)
                     for n in tree.body)
    if "run" not in names or not has_plugin:
        return "yazılan dosyada PLUGIN ya da run() yok"
    try:
        from core.plugin_loader import discover_plugins
        import tempfile
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copy2(path, Path(tmp) / path.name)
            notes = []
            registry = discover_plugins(Path(tmp), set(), logger=notes.append)
            if not registry.has(name):
                return "araç yüklenemedi: " + ("; ".join(notes)[-160:] or "bilinmeyen hata")
    except Exception as exc:
        return f"araç yüklenemedi ({type(exc).__name__})"
    return ""


def _discard(name: str) -> None:
    for path in (PLUGINS / f"{name}.py", ROOT / "tests" / f"test_{name}.py"):
        try:
            path.unlink()
        except OSError:
            pass


def finish(name: str, request: str, agent_result: str, player) -> str:
    """After the coding job: check, load, announce. Returns what was decided."""
    problem = validate(name)
    say = getattr(player, "request_say", None)
    if problem:
        _discard(name)
        msg = (f"[LEARN_SKILL_FAILED] Kullanıcının '{request}' isteği için yeni yetenek "
               f"öğrenilemedi: {problem}. Bunu bir cümlede dürüstçe söyle; başka bir yol öner.")
        if callable(getattr(player, "write_log", None)):
            player.write_log(f"SYS: Yeni yetenek öğrenilemedi — {problem}")
        if callable(say):
            say(msg)
        return problem
    announce = (f"[LEARNED_SKILL] '{name}' adlı yeni aracın hazır. Kullanıcıya tam olarak şunu söyle: "
                f"'Az önce dediğiniz şeyi yapamıyordum ama şimdi yapabiliyorum.' Sonra "
                f"'{request}' isteğini {name} aracıyla hemen yap.")
    reload = getattr(player, "reload_plugins", None)
    if callable(getattr(player, "write_log", None)):
        player.write_log(f"SYS: ✅ Yeni yetenek öğrenildi: {name}")
    if callable(reload):
        reload(announce)
    elif callable(say):
        say(announce)
    return ""


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        p = dict(parameters or {})
        request = str(p.get("request") or "").strip()
        if not request:
            return "Ne öğrenmem gerektiğini söyle."
        if player is None:
            return "Yeni yetenek öğrenme masaüstündeki FRIDAY'da çalışır."
        if not _busy.acquire(blocking=False):
            return "Şu anda zaten yeni bir yetenek öğreniyorum; bitince bunu da yaparım."
        name = free_name(slug(p.get("skill") or request))
        try:
            from actions import dev_agent
        except Exception as exc:
            _busy.release()
            return f"Kod ajanına ulaşılamadı: {exc}"

        def done(text: str) -> None:
            try:
                finish(name, request, str(text or ""), player)
            finally:
                if _busy.locked():
                    _busy.release()

        started = dev_agent._start_improve(str(ROOT), instruction_for(request, name),
                                            speak=done, player=player)
        if not str(started).startswith("[STARTED]"):
            _busy.release()
            return f"Kod ajanı başlatılamadı: {started}"
        return (f"[STARTED] Bunu henüz yapamıyorum; kod ajanı '{name}' aracını yazıyor. "
                f"Kullanıcıya bir cümlede şunu söyle: şu an yapamıyorsun, kendine öğretiyorsun, "
                f"hazır olunca haber vereceksin.")
    except Exception as exc:
        if _busy.locked():
            _busy.release()
        return f"Yeni yetenek öğrenme başlatılamadı: {exc}"
