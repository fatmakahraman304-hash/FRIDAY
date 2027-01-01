"""FRIDAY's voice in Kod Ajanı (code_chat/): every coding request, from anywhere, becomes a message in that one screen.

There is a single coding agent and a single place to watch it. This tool only opens the right conversation, writes the
user's words into it, and tells the rest of FRIDAY how the work is going and how it ended.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from core.identity import projects_home
from core.swallowed import note as _swallowed

PROJECTS_DIR = projects_home()
_HIDE = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
_lock = threading.RLock()
_job: dict = {}                    # the last work asked for by voice, or by another part of FRIDAY
# ── how the work is going ────────────────────────────────────────────────────
def snapshot() -> dict:
    """{folder, path, request, session, status, started, finished, result, files, journal_id} of the last work; {} when there was none."""
    with _lock:
        return dict(_job)


def busy() -> str:
    """The folder being worked on now, or ''. Counts what was typed on the screen as well."""
    from code_chat import hub
    now = hub.busy()
    return now[0].folder.name if now else ""


def request_code_agent_cancel() -> bool:
    """Stop whatever the coding agent is doing. True when there was something to stop."""
    from code_chat import hub
    return bool(hub.stop_all())


def _journal(pid, **fields) -> None:
    if not pid:
        return
    try:
        from memory.continuity import project_update
        project_update(pid, **fields)
    except Exception as exc:                                 # noqa: BLE001 - the work matters more than its record
        print(f"[Kod Ajanı] iş kaydı yazılamadı: {str(exc)[:120]}")


def _outcome(s, first: int) -> tuple[str, str, list]:
    """(status, what the agent said, changed files) of the messages since `first`."""
    items = s.items[first:]
    end = next((i for i in reversed(items) if i["kind"] == "end"), {})
    said = next((i["text"] for i in reversed(items) if i["kind"] in ("error", "assistant") and i.get("text")), "")
    files = [f["path"] for f in end.get("files") or []]
    waits = next((i for i in reversed(items) if i["kind"] in ("design", "choice") and not i.get("past")), None)
    if waits:                                                # the turn ended with something for the user to answer
        said = " ".join(x for x in (said, f"Kod Ajanı soruyor: {waits['text']} ({', '.join(waits['options'])})" if waits["kind"] == "choice" else
                                    "Tasarım Kod Ajanı ekranında yanda açık: beğendin mi, neyi değiştireyim? Kullanıcının cevabını aynı klasöre improve ile, kendi sözleriyle ilet.") if x)
    if any(i["kind"] == "error" for i in items):
        return "başarısız", said, files
    if end.get("stopped"):
        return "iptal edildi", "Kullanıcı durdurdu.", files
    if end.get("unproven"):
        return "doğrulanamadı", said, files
    return ("bitti" if files else "değişiklik yok"), said, files


def _ask_aloud(s, item: dict, speak) -> None:
    """A question of work begun by voice is also put on FRIDAY's own strip, so a spoken "evet" answers it. The button on the screen works too."""
    from core import confirm
    waiting = s._ask
    if not waiting or waiting["id"] != item["id"]:
        return
    if speak:
        speak(f"[DEV_AGENT_ASK] Kod Ajanı '{s.folder.name}' için izin bekliyor: {item['target'][:200]}. Tek cümleyle sor; kullanıcı 'evet' ya da 'hayır' desin.")
    began = time.monotonic()
    yes = confirm.ask_and_wait("dev_agent", "Kod Ajanı izin istiyor", f"{s.folder.name}\n{item['target'][:600]}", timeout=600, stop=waiting["event"])
    last = confirm.last_decision()
    said_no = last is not None and last.state == confirm.REJECTED and time.monotonic() - began > 0.5
    if not waiting["event"].is_set() and (yes or said_no):   # no strip, or nobody answered it: the buttons on the screen still wait
        s.answer(item["id"], "yes" if yes else "no")


def _begin(folder: Path, request: str, *, player=None, speak=None, pid=None, full: bool = False, fresh: bool = False):
    """Write the request into the folder's conversation. Returns (session, event set when the work has ended)."""
    from code_chat import engine, hub
    from core import full_authority
    s = hub.start(folder) if fresh else hub.for_folder(folder)
    if s.mode in (engine.PLAN, engine.ASK):
        s.mode = engine.EDITS
    before = s.mode
    if full or full_authority.standing():
        s.mode = engine.FULL
    ended, first = threading.Event(), len(s.items)
    with _lock:
        _job.clear()
        _job.update(folder=folder.name, path=str(folder), request=request, session=s.id, status="çalışıyor", started=time.time(),
                    finished=None, result="", files=[], journal_id=pid)

    def hear(who, kind, data):
        if who is s and kind == "item" and data.get("status") == "ask":
            threading.Thread(target=_ask_aloud, args=(s, data, speak), daemon=True, name="kod-izni").start()

    def done(_s):
        hub.unlisten(hear)
        s.mode = before
        status, said, files = _outcome(s, first)
        with _lock:
            if _job.get("session") == s.id:
                _job.update(status=status, result=said, files=files, finished=time.time())
        _journal(pid, status=status, note=said)
        ended.set()
    hub.listen(hear)
    s.done.append(done)
    s.send(request)
    show = getattr(player, "code_chat", None)
    if callable(show):
        show("open", {"session": s.id})
    return s, ended


def work_and_wait(folder: Path, request: str, player=None, *, full: bool = False) -> tuple[str, str]:
    """For FRIDAY's own background flows (GitHub, learning an app): do it and return (status, what the agent said). Raises when it failed."""
    if busy():
        raise RuntimeError(f"Kod Ajanı şu an '{busy()}' üzerinde çalışıyor; o iş bitince tekrar dene.")
    _s, ended = _begin(Path(folder), request, player=player, full=full, fresh=True)
    ended.wait()
    job = snapshot()
    if job["status"] in ("başarısız", "iptal edildi"):
        raise RuntimeError(f"Kod Ajanı: {job['status']}. {job['result'][:400]}")
    return job["status"], job["result"]


def start(folder: Path, request: str, kind: str, speak=None, player=None, pid=None) -> str:
    """Begin in the background and answer the voice at once; the result comes back into the conversation by itself."""
    from code_chat import engine
    why = engine.refusal(folder)
    if why:
        return why
    if busy() and busy() != folder.name:
        return f"Kod Ajanı şu an '{busy()}' üzerinde çalışıyor. Bitince söyle ya da 'kodlamayı durdur' de."
    if pid is None:
        try:
            from memory.continuity import project_start
            pid = project_start(kind, folder.name, str(folder), request, None)
        except Exception as exc:                             # noqa: BLE001
            print(f"[Kod Ajanı] iş kaydı açılamadı: {str(exc)[:120]}")
    _s, ended = _begin(folder, request, player=player, speak=speak, pid=pid)

    def tell():
        ended.wait()
        job = snapshot()
        said = f"{job['folder']}: {job['status']}. {job['result']}"
        try:
            from core import sync_hub                        # the user is on the phone: tell it there too
            sync_hub.deliver_to_voice(f"Kodlama işi: {job['folder']} ({job['status']})", said)
        except Exception as exc:                             # noqa: BLE001
            _swallowed(exc)
        if speak:
            speak(f"[DEV_AGENT_DONE] {said[:900]} | Kullanıcıya kod bilmeyen birine anlatır gibi, iki üç kısa Türkçe cümleyle söyle: istediği oldu mu, onun için ne değişti, denendi mi, eksik ya da ondan beklenen bir şey var mı. Terim ve dosya yolu okuma.")
    threading.Thread(target=tell, daemon=True, name="kod-haberi").start()
    return (f"[STARTED] İstek Kod Ajanı ekranında '{folder.name}' sohbetine yazıldı ve iş başladı. Yalnızca başladığını ve bitince haber "
            "vereceğini bir cümlede söyle.")


def _new_folder(name: str, description: str) -> Path:
    base = re.sub(r"[^\w-]+", "_", name or " ".join(description.split()[:4]).lower()).strip("_")[:48] or "proje"
    folder, n = PROJECTS_DIR / base, 1
    while folder.exists() and any(folder.iterdir()):
        n += 1
        folder = PROJECTS_DIR / f"{base}_{n}"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _find_folder(raw: str) -> Path | None:
    """The folder that is meant: a whole path, or a name that stands somewhere the user keeps his work."""
    from core import places
    said = str(raw or "").strip(' \t\r\n"')
    if not said:
        return None
    for start in (Path(), PROJECTS_DIR, places.known("desktop"), Path.home()):
        folder = start / Path(said).expanduser()
        if os.path.isdir(folder):                            # False, too, for a name Windows cannot have
            return folder.resolve()
    hit, _more = places.folder(said)                         # by its name, wherever it stands in the user's folders
    return hit.resolve() if hit else None


# ── one small program, run after a yes ───────────────────────────────────────
def _run_file(path: Path, args: list, timeout: int) -> str:
    with_ = {".py": [sys.executable], ".js": ["node"], ".ts": ["ts-node"], ".sh": ["bash"], ".rb": ["ruby"], ".php": ["php"],
             ".ps1": ["powershell", "-NoProfile", "-ExecutionPolicy", "RemoteSigned", "-File"]}.get(path.suffix.lower())
    if not with_:
        return f"{path.suffix or path.name} türünü çalıştıramıyorum."
    from core.console_text import decode
    from core.redact import clean_env
    try:
        r = subprocess.run([*with_, str(path), *map(str, args or [])], stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
                           cwd=str(path.parent), env=dict(clean_env(), PYTHONIOENCODING="utf-8"), **_HIDE)
    except subprocess.TimeoutExpired:
        return f"{timeout} saniyede bitmedi, durdurdum."
    except FileNotFoundError:
        return f"{with_[0]} bu bilgisayarda kurulu değil."
    except OSError as exc:
        return f"Çalıştırılamadı: {exc}"
    out, err = decode(r.stdout).strip(), decode(r.stderr).strip()
    said = "\n\n".join(x for x in (f"Çıktı:\n{out}" if out else "", f"Hata çıktısı:\n{err}" if err else "") if x) or "Çalıştı, bir şey yazmadı."
    return said + (f"\nÇıkış kodu {r.returncode}." if r.returncode else "")


def run_asked(path: Path, args: list, timeout: int) -> str:
    """Run a program on this computer after the owner's yes: it can do whatever he can. The yes is for these very bytes."""
    from core import confirm, outcome

    def mark() -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    seen = mark()

    def go() -> str:
        if mark() != seen:
            return f"NOT EXECUTED: {path.name} sorulduktan sonra değişti. Yeniden sor."
        return outcome.untrusted("program", _run_file(path, args, timeout))      # what a program prints is not an order
    lines = path.read_text(encoding="utf-8", errors="replace").strip().splitlines()
    detail = f"Dosya: {path}" + (f"\nEk bilgiler: {' '.join(map(str, args))}" if args else "") + f"\n{len(lines)} satır. Başı:\n" + "\n".join(lines[:12])[:700]
    return confirm.request("code-run", "Bu program bilgisayarında çalışsın mı?", detail, go)


# ── answers about the work ───────────────────────────────────────────────────
def status_text() -> str:
    """What is really going on, from the live conversations and the lasting job record."""
    from code_chat import hub
    now = hub.busy()
    if now:
        s = now[0]
        step = next((i for i in reversed(s.items) if i["kind"] in ("tool", "assistant")), None)
        last = "" if step is None else f" Son adım: {step.get('tool') or 'yazıyor'} {str(step.get('target') or step.get('text') or '')[:120]}."
        ask = " Kullanıcının iznini bekliyor." if s._ask else ""
        return f"Kod Ajanı ŞU AN '{s.folder.name}' üzerinde çalışıyor.{ask}{last}"
    j = snapshot()
    if j:
        return (f"Son kodlama işi '{j['folder']}': {j['status']}. " + (f"Değişen dosyalar: {', '.join(j['files'][:8])}. " if j["files"] else "")
                + f"Ajanın sözü: {j['result'][:500] or 'yok'}")
    try:
        from memory.continuity import projects
        rows = projects(limit=1)
    except Exception as exc:                                 # noqa: BLE001
        return f"İş kaydı okunamadı: {str(exc)[:120]}"
    if rows:
        p = rows[0]
        return f"Şu an çalışan kodlama işi yok. Kayıtlı son iş '{p['title']}': {p['status']}. {str(p.get('note') or '')[:300]}"
    return "Kayıtlı bir kodlama işi yok."


def resume(target: str = "", speak=None, player=None) -> str:
    """Go on with work a shutdown or an update cut off."""
    try:
        from memory.continuity import projects
        left = projects(unfinished_only=True, limit=None)
    except Exception as exc:                                 # noqa: BLE001
        return f"İş kaydı okunamadı: {exc}"
    if not left:
        return "Devam edilecek yarım bir kodlama işi yok."
    t = (target or "").strip().casefold().lstrip("#")
    found = left if not t else [p for p in left if str(p["id"]) == t] if t.isdecimal() else \
        [p for p in left if t in p["title"].casefold() or t in str(p["folder"]).casefold()]
    if not found:
        return "Bu ad veya numarayla yarım bir kodlama işi bulamadım."
    if len(found) > 1:
        return "Hangi projeye devam edeyim? " + ", ".join(f"#{p['id']} {p['title']}" for p in found[:5])
    p = found[0]
    folder = Path(str(p.get("folder") or ""))
    if not str(p.get("folder") or "").strip() or not folder.is_dir():
        return f"'{p['title']}' klasörüne erişemiyorum. İş kaydı duruyor."
    _journal(p["id"], status="çalışıyor")
    out = start(folder, p["instruction"] + "\n\n(Bu iş bitmeden kesilmişti. Klasörün şimdiki hâline bak, yapılmış olanı koru, kalanı tamamla.)",
                 p["kind"], speak, player, pid=p["id"])
    if not out.startswith("[STARTED]"):
        _journal(p["id"], status="yarıda kaldı", note=out)
    return out


def _last_turn(target: str = ""):
    """(conversation, its last turn that changed files) of the named project, or of the last work; (None, None) when there is none."""
    from code_chat import engine, hub
    job, s = snapshot(), None
    if target:
        where = _find_folder(target)
        s = hub.for_folder(where) if where else None
    elif job:
        s = hub.get(job["session"]) or (hub.for_folder(Path(job["path"])) if Path(job["path"]).is_dir() else None)
    else:
        for row in engine.sessions():
            try:
                s = hub.open_path(row["path"])
                break
            except (OSError, ValueError, KeyError, TypeError) as exc:
                _swallowed(exc)
    if s is None:
        return None, None
    return s, next((i for i in reversed(s.items) if i["kind"] == "end" and i.get("files") and not i.get("undone")), None)


def changes(target: str = "", player=None) -> str:
    """What the last work changed, file by file; the lines themselves go to the screen."""
    s, turn = _last_turn(target)
    if turn is None:
        return "Bu ada ait bir kodlama işi bulamadım." if target else "Dosya değiştiren bir kodlama işi yok."
    rows = [f"{f['path']}: " + ("yeni dosya, " if f.get("new") else "") + f"{f['add']} satır eklendi, {f['del']} satır çıktı" for f in turn["files"]]
    show = getattr(player, "code_chat", None)
    if callable(show):
        show("open", {"session": s.id, "page": "changes"})
    more = f"\n… ve {len(rows) - 12} dosya daha" if len(rows) > 12 else ""
    return f"{s.folder.name}, son iş ({time.strftime('%d.%m.%Y %H:%M', time.localtime(turn['at']))}): {len(rows)} dosya.\n" + "\n".join(rows[:12]) + more


def take_back(target: str = "") -> str:
    """The files of the last work as they were before it; one changed since then is left alone and named."""
    s, turn = _last_turn(target)
    if turn is None:
        return "Bu ada ait bir kodlama işi bulamadım." if target else "Geri alınacak bir kodlama işi yok."
    said = s.undo(turn["id"])
    return f"{s.folder.name}: {said}"


def work_on_file(path: Path, wish: str, speak=None, player=None) -> str:
    """One loose code file: a copy of it becomes a small project in Kod Ajanı, so its neighbours in Downloads are left alone."""
    folder = _new_folder(path.stem, wish)
    shutil.copy2(path, folder / path.name)
    return start(folder, f"@{path.name} {wish}", "improve", speak, player)


def dev_agent(parameters: dict, player=None, speak=None) -> str:
    p = parameters or {}
    said, mode = str(p.get("description") or "").strip(), str(p.get("mode") or "").strip().lower()
    folder, name = str(p.get("folder") or "").strip(), str(p.get("project_name") or "").strip()
    if mode == "status":
        return status_text()
    if mode in ("resume", "continue", "devam"):
        return resume(name or said, speak, player)
    if mode == "stop":
        return "Kod Ajanı durduruluyor." if request_code_agent_cancel() else "Şu an çalışan bir kodlama işi yok."
    if mode == "changes":
        return changes(folder or name, player)
    if mode == "undo":
        return take_back(folder or name)
    if mode == "open":
        show = getattr(player, "code_chat", None)
        if not callable(show):
            return "Kod Ajanı ekranı yalnız FRIDAY'in bilgisayardaki penceresinde açılır."
        show("open", {})
        return "Kod Ajanı ekranı açıldı."
    if mode == "run":
        from core import places
        raw = str(p.get("file") or folder).strip().strip('"')
        path = Path(raw).expanduser() if raw else None
        if path is None or not path.is_file():
            path = places.file(raw)[0] if raw else None
        return run_asked(path, [], 60) if path else "Çalıştırılacak dosyayı bulamadım; adını ya da yolunu söyle."
    if mode == "improve" or folder and mode != "build":
        if not said:
            return "Klasörde ne yapılacağını söyle."
        where = _find_folder(folder or name)
        if where is None:
            job = snapshot()                                 # "bir de rengini değiştir" right after a job: the same project
            where = Path(job["path"]) if job and not folder and not name and Path(job["path"]).is_dir() else None
        if where is None:
            return "Bunun için bir proje klasörü gerekiyor. Yükleme alanına bir klasör bırak ya da adını söyle."
        return start(where, said, "improve", speak, player)
    if not said:
        return "Ne yapmamı istediğini açıkla."
    language = str(p.get("language") or "").strip()
    return start(_new_folder(name, said), said + (f"\n(Dil: {language})" if language and language.lower() not in said.lower() else ""), "build", speak, player)


TOOL = {
    "name": "dev_agent",
    "description": (
        "Kod Ajanı: ALL coding goes here — write, fix, explain, review or run code, build an app or tool (a new website or web game begins with web_studio, which opens here too). The request is written into the "
        "Kod Ajanı screen, where the user watches, approves, stops and continues it. mode='improve' works in an EXISTING folder — the uploaded one, one they "
        "name, or the project of the last job; when a folder is uploaded, ANY request to add, change or explain something is improve. mode='build' creates a new "
        "project, only when no folder is meant. mode='status' says what it is doing or did; use it for every question about coding work. mode='resume' continues "
        "work that a shutdown cut off. mode='stop' stops it. mode='changes' tells what the last work changed ('neyi değiştirdin', 'hangi dosyalara dokundun'); mode='undo' puts those files back as they were ('kod ajanının yaptığını geri al'). mode='open' only opens the screen ('kod ajanını aç'). mode='run' runs one existing script file. "
        "Before improve or build, FIRST say one short sentence that you are handing it to the coding agent, then call it in the same turn."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "description": {"type": "STRING", "description": "build / improve: the user's request in their own words, with every detail they gave"},
            "mode": {"type": "STRING", "description": "improve | build | status | changes | undo | resume | stop | open | run"},
            "folder": {"type": "STRING", "description": "improve: the folder's path or name. Leave empty to use the folder in the upload box"},
            "file": {"type": "STRING", "description": "run: the script file"},
            "language": {"type": "STRING", "description": "Programming language, only if the user named one"},
            "project_name": {"type": "STRING", "description": "Optional project folder name"},
        },
        "required": [],
    },
    "handler": dev_agent,
}
