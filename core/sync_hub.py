"""
core/sync_hub.py — one FRIDAY on every device: the shared memory and the
mailbox, kept in a private GitHub gist.

The web FRIDAY (web/, served from GitHub Pages over HTTPS) runs on the phone,
tablet, TV, projector or watch on its own — its brain is Gemini, reached
directly from the device — so it keeps working when this computer is off. What
the devices share lives in one secret gist of the user's own GitHub account:

    memory.json          the long-term facts ({category: {key: {value, updated}}}),
                         the same shape as memory/long_term.json on the desktop
    recent.json          the last turns of conversation from every device
    device-<id>.json     each device's heartbeat (name, kind, last seen)
    inbox-<id>.json      commands other devices sent to this computer
    outbox-<id>.json     this computer's answers to them

This module is the desktop side: it merges memory both ways, keeps the
heartbeat, and runs commands that arrive in the inbox through the normal voice
session (so the phone can ask the laptop to open a file, write code in the
project, look at the screen…) and writes the answer back.

Standard library only (urllib); nothing here raises into the caller.
"""

from __future__ import annotations
from core.statefile import Maybe, Must, fit
from core.swallowed import note as _swallowed
from core import testing as _testing

import json
import platform
import re
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit
import uuid
from datetime import datetime, timezone
from pathlib import Path

API = "https://api.github.com"
NAMESPACE = "everywhere"               # plugin config block holding token + gist id
# Every device shares one GitHub allowance (5000 requests an hour per token), and each
# write makes every other device's next read a counted one. So: quick polling only while
# something is going on, a slower heartbeat, and a pause when the allowance is used up.
POLL_SECONDS = 4.0                     # while busy (a turn, a command, a reply on its way)
IDLE_POLL_SECONDS = 12.0               # otherwise
BUSY_WINDOW = 120.0                    # stay quick this long after the last activity
RATE_LIMIT_PAUSE = 600.0
MEMORY_EVERY = 120.0
HEARTBEAT_EVERY = 60.0
PRESENCE_EVERY = 600.0                 # ntfy.sh takes 250 messages a day from one address, and every device at home shares it
ALIVE_SECONDS = 210.0                  # a device not heard from for this long is away
CLAIM_SECONDS = 300.0                  # "I'm talking to THIS device" lasts this long

# Who answers out loud when several devices are on at once. Every device hears
# and understands; exactly one speaks. The phone first, then the computer, then
# the rest — unless the user just turned to a device on purpose (tapped its
# microphone, typed into it), which wins for a few minutes.
VOICE_PRIORITY = {"phone": 1, "pc": 2, "tablet": 3, "tv": 4, "projector": 4, "watch": 5}
RECENT_MAX = 40
RECENT_SECONDS = 1800.0
REPLY_WAIT = 90.0                      # how long a command waits for FRIDAY's answer

_state = {"thread": None, "stop": threading.Event(), "inject": None, "pending": [],
          "etag": "", "last_memory": 0.0, "last_beat": 0.0, "turns": [], "lock": threading.Lock(),
          "status": "kapalı", "done": set(), "claim": "", "active": True,
          "owner": None, "on_owner": None, "devices": [], "rem_new": [], "on_reminder": None,
          "rem_known": None, "out_cmds": [], "recent": [], "img_new": [], "gallery": [],
         
          "push_keys": None, "push_subs": {}, "pushed": set(), "push_gone": set(),
          "journal": None, "journal_required": False}

_DURABLE_QUEUES = ("pending", "turns", "out_cmds", "img_new", "rem_new")
_start_lock = threading.Lock()


def _save_queues_locked(replacements=None):
    """Commit a candidate snapshot before changing the live queues; lock held."""
    journal = _state.get("journal")
    if journal is None and _state.get("journal_required"):
        raise RuntimeError("Cihaz kayıtları açılamadı; işlem kuyruğa alınmadı.")
    if journal is not None:
        replacements = replacements or {}
        journal.save({name: replacements.get(name, _state[name]) for name in _DURABLE_QUEUES})


def _enqueue_locked(name, item):
    _save_queues_locked({name: [*_state[name], item]})
    _state[name].append(item)


def _set_reply_locked(cid, text):
    """Persist a reply before exposing it to the sync loop; lock held."""
    pending = _state["pending"]
    idx = next((i for i, p in enumerate(pending) if p.get("id") == cid and p.get("reply") is None), None)
    if idx is None:
        return False
    updated = dict(pending[idx], reply=text)
    candidate = list(pending)
    candidate[idx] = updated
    _save_queues_locked({"pending": candidate})
    pending[idx]["reply"] = text
    return True


def _reply_locked(cid, text):
    if not _set_reply_locked(cid, text) and not any(p.get("id") == cid for p in _state["pending"]):
        _enqueue_locked("pending", {"id": cid, "at": time.time(), "reply": text})


def _ensure_pending_locked(cid):
    if not any(p.get("id") == cid for p in _state["pending"]):
        _enqueue_locked("pending", {"id": cid, "at": time.time(), "reply": None})


def _log(msg: str) -> None:
    """print() that cannot fail: a Windows console in cp1252 raises on Turkish
    letters, and under pythonw there may be no console at all."""
    try:
        print(msg)
    except Exception:
        try:
            print(str(msg).encode("ascii", "replace").decode("ascii"))
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)


# ── settings ──────────────────────────────────────────────────────────────────

def settings() -> dict:
    try:
        from memory.config_manager import get_plugin_config
        return dict(get_plugin_config(NAMESPACE) or {})
    except Exception:
        return {}


def save_settings(**values) -> None:
    try:
        from memory.config_manager import save_plugin_config
        cur = settings()
        cur.update(values)
        save_plugin_config(NAMESPACE, cur)
    except Exception as exc:
        _log(f"[Sync] Ayar kaydedilemedi: {exc}")


def device_id() -> str:
    try:
        from core.this_device import device_id as _did
        return _did()
    except Exception:
        s = settings()
        if not s.get("device_id"):
            save_settings(device_id=uuid.uuid4().hex[:12])
        return settings().get("device_id", "pc")


def device_name() -> str:
    try:
        from core.this_device import device_name as _dn
        return _dn()
    except Exception:
        return platform.node() or "Bilgisayar"


# ── GitHub gist ───────────────────────────────────────────────────────────────

PARTIAL = "GitHub'dan eksik yanıt geldi. Eşitleme ertelendi."


def _req(method: str, path: str, token: str, body: dict | None = None,
         etag: str = "", timeout: float = 15.0):
    """(status, json|None, etag). Never raises."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    req.add_header("User-Agent", "FRIDAY-sync")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if etag:
        req.add_header("If-None-Match", etag)
    try:
        ctx = None
        try:
            from core import tls
            ctx = tls.context() if hasattr(tls, "context") else None
        except Exception:
            ctx = None
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            raw = r.read().decode("utf-8", errors="replace") or "null"
            try:
                return r.status, json.loads(raw), r.headers.get("ETag", "")
            except ValueError:                     # a proxy's page, or an answer cut in half
                return 0, {"message": PARTIAL}, ""
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return 304, None, etag
        try:
            if e.headers.get("X-RateLimit-Remaining") == "0":
                _state["rate_reset"] = float(e.headers.get("X-RateLimit-Reset") or 0)
        except (TypeError, ValueError, AttributeError) as _swallowed_exc:
            _swallowed(_swallowed_exc)
        try:
            msg = json.loads(e.read().decode("utf-8"))
        except Exception:
            msg = None
        return e.code, msg, ""
    except Exception as exc:
        return 0, {"message": str(exc)}, ""


def create_gist(token: str, key: str = "") -> tuple[str, str]:
    """A new secret gist for this user, sealed from the first byte when `key` is given. (gist_id, error)."""
    from core import memory_vault
    start = memory_vault.seal_files(key, {"memory.json": json.dumps(_empty_memory(), ensure_ascii=False),
                                          "recent.json": "[]"})
    body = {"description": "FRIDAY — ortak hafıza (gizli, silme)", "public": False,
            "files": {**{n: {"content": t} for n, t in start.items()},
                      "README.md": {"content": "FRIDAY'ın cihazlar arası ortak hafızası. Silme."}}}
    st, js, _ = _req("POST", "/gists", token, body)
    if st == 201 and js and js.get("id"):
        return js["id"], ""
    if st == 401:
        return "", "GitHub anahtarı geçersiz."
    if st in (403, 404):
        return "", "Anahtarın 'gist' izni yok."
    return "", (js or {}).get("message", f"GitHub yanıtı {st}") if isinstance(js, dict) else f"GitHub yanıtı {st}"


def _whole(js: dict) -> bool:
    """Is this the gist as it is, with every file in it? An answer without its files is not an empty memory: taken for one,
    the next write would put this computer's notes in place of everybody's. The same rule as filesOf in web/vault.js."""
    files = js.get("files")
    return (isinstance(files, dict) and bool(files) and not js.get("truncated")
            and all(isinstance(f, dict) and (f.get("truncated") or isinstance(f.get("content"), str)) for f in files.values()))


def _read_raw(token: str, gist_id: str, etag: str = ""):
    """(files exactly as stored | None when unchanged, etag, error)."""
    st, js, tag = _req("GET", f"/gists/{gist_id}", token, etag=etag)
    if st == 304:
        return None, etag, ""
    if st != 200 or not isinstance(js, dict):
        return {}, "", (js or {}).get("message", f"GitHub {st}") if isinstance(js, dict) else f"GitHub {st}"
    if not _whole(js):
        return {}, "", PARTIAL
    files = {}
    for name, f in js["files"].items():
        if f.get("truncated"):
            try:
                url = f["raw_url"]
                origin = urlsplit(url)
                if origin.scheme != "https" or origin.netloc.lower() != "gist.githubusercontent.com":
                    raise ValueError("unexpected raw origin")
                rq = urllib.request.Request(url, headers={"User-Agent": "FRIDAY-sync"})
                rq.add_unredirected_header("Authorization", f"Bearer {token}")
                with urllib.request.urlopen(rq, timeout=15) as r:
                    files[name] = r.read().decode("utf-8")
            except (OSError, ValueError, KeyError):
                # Partial snapshots can make a failed download look like an
                # empty memory or inbox and cause the next PATCH to erase it.
                return {}, "", "Gist dosyası eksik alındı. Eşitleme ertelendi."
        else:
            files[name] = f["content"]
    return files, tag, ""


def _read_open(token: str, gist_id: str, etag: str, key: str):
    from core import memory_vault
    files, tag, err = _read_raw(token, gist_id, etag)
    if err or files is None:
        return files, tag, err
    if "moved.json" in files:
        return {}, "", ("Ortak hafıza şifreli yeni yerine taşındı; taşıyan bilgisayardan kurulum bağlantısını al.")
    try:
        return memory_vault.open_files(key, files), tag, ""
    except memory_vault.VaultError as exc:
        return {}, "", str(exc)                    # a failed read: the caller writes nothing


def read_gist(token: str, gist_id: str, etag: str = ""):
    """(files {name: text} | None when unchanged, etag, error). Sealed files come back readable; if one of
    them does not open, the whole read is an error."""
    return _read_open(token, gist_id, etag, memory_key())


def write_files(token: str, gist_id: str, files: dict) -> bool:
    """Write files into the gist (sealed when the memory is encrypted); None deletes that file."""
    return _write_sealed(token, gist_id, files, memory_key())


def _write_sealed(token: str, gist_id: str, files: dict, key: str) -> bool:
    from core import memory_vault
    try:
        ready = memory_vault.seal_files(key, files)
    except Exception as exc:                       # never fall back to readable text
        _log(f"[Sync] Ortak hafıza şifrelenemedi, yazılmadı: {exc}")
        return False
    st, js, _ = _req("PATCH", f"/gists/{gist_id}", token,
                      {"files": {k: (None if v is None else {"content": v}) for k, v in ready.items()}})
    _state["write_said"] = "" if st == 200 else f"GitHub {st} {(js or {}).get('message', '') if isinstance(js, dict) else ''}".strip()[:80]
    return st == 200


def memory_key() -> str:
    """The key of the shared memory, '' while it is not encrypted (core/memory_vault.py)."""
    return str(settings().get("memory_secret") or "")


_cycle_lock = threading.RLock()                    # a sync cycle and the move to encryption never overlap


def encrypt_memory(progress=None) -> tuple[bool, str]:
    """Move the shared memory into a NEW, encrypted gist without losing anything.

    A new gist, not the old one in place, for two reasons: GitHub keeps every old version of a gist, so
    readable text would stay in its history; and a device still running an older FRIDAY would not understand
    sealed files and could write over them. Steps: read all → save a copy on this computer → write the sealed
    copy → read it back and compare → only then switch this computer and mark the old gist as moved. The old
    gist is not deleted: that is the owner's decision."""
    from core import memory_vault
    say = progress or (lambda _m: None)
    with _cycle_lock:
        s = settings()
        token, old = s.get("github_token", ""), s.get("gist_id", "")
        if not (token and old):
            return False, "Ortak hafıza kurulu değil."
        if s.get("memory_secret"):
            return False, "Ortak hafıza zaten şifreli."
        files, _t, err = _read_open(token, old, "", "")
        if err or not files:
            return False, f"Ortak hafıza okunamadı, hiçbir şey değişmedi: {err or 'boş yanıt'}"
        try:
            backup = _backup_memory(files)
        except OSError as exc:
            return False, f"Yedek alınamadı, hiçbir şey değişmedi: {exc}"
        say(f"Yedek alındı: {backup}")

        key = memory_vault.new_key()
        made: list[str] = []

        def copy(title: str, content: dict) -> str:
            body = {n: t for n, t in content.items() if n not in memory_vault.PLAIN_OK and t}
            st, js, _ = _req("POST", "/gists", token, {
                "description": title, "public": False,
                "files": {"README.md": {"content": "FRIDAY'ın şifreli ortak hafızası. Silme."}}})
            gid = (js or {}).get("id") if st == 201 and isinstance(js, dict) else ""
            if not gid:
                raise OSError(f"yeni gist açılamadı (GitHub {st})")
            made.append(gid)
            names = sorted(body)
            for i in range(0, len(names), 20):
                if not _write_sealed(token, gid, {n: body[n] for n in names[i:i + 20]}, key):
                    raise OSError("şifreli kopya yazılamadı")
            back, _tag, why = _read_open(token, gid, "", key)
            if why or {n: t for n, t in back.items() if n not in memory_vault.PLAIN_OK} != body:
                raise OSError(f"şifreli kopya doğrulanamadı {why}")
            return gid

        try:
            new = copy("FRIDAY — ortak hafıza (şifreli, silme)", files)
            # what other devices wrote while this was copying
            late, _t, err = _read_open(token, old, "", "")
            if err:
                raise OSError(err)
            changed = {n: t for n, t in late.items()
                       if t and t != files.get(n) and n not in memory_vault.PLAIN_OK}
            if changed and not _write_sealed(token, new, changed, key):
                raise OSError("son değişiklikler kopyalanamadı")
            save_settings(gist_id=new, memory_secret=key, old_gist_id=old)
            now_s = settings()
            if now_s.get("gist_id") != new or now_s.get("memory_secret") != key:
                save_settings(gist_id=old, memory_secret="")
                raise OSError("ayar bu bilgisayara kaydedilemedi")
        except Exception as exc:                                   # noqa: BLE001 — anything: stay on the old one
            for gid in made:                                       # only the half copies made a moment ago
                _req("DELETE", f"/gists/{gid}", token)
            return False, f"Şifreleme tamamlanmadı, eski hafıza aynen duruyor: {exc}"
        _state["etag"] = ""
        marked = _write_sealed(token, old, {"moved.json": json.dumps({"moved": True, "ts": _now()})}, "")
    return True, ("Ortak hafıza artık bu cihazlarda şifreleniyor. Telefon, tablet ve projeksiyon için yeni karekodu "
                  f"bir kez okut. Yedek: {backup}. Eski, okunabilir kopya GitHub'da duruyor; bütün cihazlar "
                  "bağlanınca silebilirsin."
                  + ("" if marked else " (Eski kopyaya 'taşındı' notu yazılamadı; okutulmayan cihazlar eskisini kullanır.)"))


def restore_memory(text: str) -> tuple[bool, str]:
    """Connect this computer to the encrypted memory again from the recovery text (code + gist id).
    Nothing is saved unless that memory really opens with the code."""
    from core import memory_vault
    ids = re.findall(r"(?<![0-9A-Za-z])[0-9a-f]{20,40}(?![0-9A-Za-z])", str(text or ""))
    codes = re.findall(r"(?:[A-Za-z2-7]{4}[- ]){13}[A-Za-z2-7]{4}", str(text or ""))
    if not ids or not codes:
        return False, "Panoda kurtarma kodu ve ortak hafıza kimliği birlikte bulunamadı."
    token = settings().get("github_token", "")
    if not token:
        return False, "Önce GitHub anahtarı gerekli."
    try:
        key = memory_vault.from_recovery(codes[0])
    except memory_vault.VaultError as exc:
        return False, str(exc)
    files, _tag, err = _read_open(token, ids[0], "", key)
    if err or "memory.json" not in (files or {}):
        return False, f"Bu kodla ortak hafıza açılamadı, hiçbir şey değişmedi: {err or 'hafıza dosyası yok'}"
    with _cycle_lock:
        save_settings(gist_id=ids[0], memory_secret=key)
        _state["etag"] = ""
    return True, "Ortak hafıza geri geldi; bu bilgisayar yeniden bağlı."


def _backup_folder() -> Path:
    from core.identity import artifact_home
    return artifact_home(Path.home()) / "yedek"


def _backup_memory(files: dict) -> Path:
    folder = _backup_folder()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"ortak-hafiza-{time.strftime('%Y%m%d-%H%M%S')}.json"
    text = json.dumps({"hafiza": files}, ensure_ascii=False, indent=1)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    if json.loads(tmp.read_text(encoding="utf-8")) != {"hafiza": files}:
        raise OSError("yedek doğrulanamadı")
    tmp.replace(path)
    return path


def remove_devices(names_or_ids, stale_only: bool = False) -> tuple[list[str], str]:
    """Remove devices from the shared brain: their heartbeat, mailbox and reports.
    names_or_ids: ids, names or kinds ('telefon'); empty with stale_only=True means every
    device not seen for three minutes. A device still running FRIDAY writes itself back.
    Returns (removed names, message)."""
    s = settings()
    token, gid = s.get("github_token", ""), s.get("gist_id", "")
    if not (token and gid):
        return [], "Ortak hafıza kurulu değil."
    files, _tag, err = read_gist(token, gid)
    if err or files is None:
        return [], f"Ortak hafızaya ulaşılamadı: {err}"
    me = device_id()
    devs = []
    for name, text in files.items():
        if name.startswith("device-"):
            try:
                d = json.loads(text)
                if isinstance(d, dict) and d.get("id") and d["id"] != me:
                    devs.append(d)
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
    wanted = [str(x).strip() for x in (names_or_ids or []) if str(x).strip()]
    if wanted:
        chosen = []
        for w in wanted:
            exact = [d for d in devs if d["id"] == w or str(d.get("name", "")).casefold() == w.casefold()]
            pick = exact or ([find_device(w, devs)] if find_device(w, devs) else [])
            chosen += [d for d in pick if d not in chosen]
    else:
        chosen = []
    if stale_only:
        chosen = [d for d in (chosen or devs) if not device_online(d)]
    if not chosen:
        return [], "Kaldırılacak cihaz bulunamadı."
    writes = {}
    for d in chosen:
        for prefix in ("device-", "inbox-", "outbox-", "diag-", "projects-"):
            name = f"{prefix}{d['id']}.json"
            if name in files:
                writes[name] = None
    if not write_files(token, gid, writes):
        return [], "Ortak hafızaya yazılamadı; biraz sonra yeniden dene."
    ids = {d["id"] for d in chosen}
    _state["devices"] = [d for d in _state["devices"] if d.get("id") not in ids]
    known = _state.get("known_devices")
    if isinstance(known, dict):
        for i in ids:
            known.pop(i, None)
        _save_known_devices(known)
    _state["etag"] = ""
    names = [str(d.get("name") or d["id"]) for d in chosen]
    return names, f"{len(names)} cihaz kaldırıldı: {', '.join(names)}."


# ── memory merge ──────────────────────────────────────────────────────────────

# "instructions" too: how the user wants FRIDAY to behave, said once, holds on every device
_CATS = ("identity", "instructions", "preferences", "projects", "relationships", "wishes", "notes")


def _empty_memory() -> dict:
    return {c: {} for c in _CATS}


def _entry(v) -> dict:
    if isinstance(v, dict):
        return {"value": str(v.get("value") if v.get("value") is not None else ""), "updated": str(v.get("updated") or "")}
    return {"value": str(v if v is not None else ""), "updated": ""}


def merge_memory(a: dict, b: dict) -> dict:
    """Union of two memories; for a key in both, the newer `updated` wins
    (ties keep `a`). Unknown categories are kept as they are."""
    out: dict = {}
    gone = [d if isinstance(d, dict) else {} for d in ((a or {}).get("_deleted"), (b or {}).get("_deleted"))]
    tomb = {k: str(t) for k, t in gone[0].items()}
    for k, t in gone[1].items():
        if k not in tomb or str(t) > str(tomb[k]):
            tomb[k] = str(t)
    for cat in set(_CATS) | set((a or {}).keys()) | set((b or {}).keys()):
        if cat == "_deleted":
            continue
        ca, cb = (a or {}).get(cat), (b or {}).get(cat)
        if not isinstance(ca, dict) and not isinstance(cb, dict):
            if ca is not None or cb is not None:
                out[cat] = ca if ca is not None else cb
            continue
        ca, cb = ca if isinstance(ca, dict) else {}, cb if isinstance(cb, dict) else {}
        merged = {}
        for key in set(ca) | set(cb):
            if key in ca and key in cb:
                ea, eb = _entry(ca[key]), _entry(cb[key])
                merged[key] = eb if eb["updated"] > ea["updated"] else ea
            else:
                merged[key] = _entry(ca[key] if key in ca else cb[key])
        for key in list(merged):
            t = tomb.get(f"{cat}/{key}")
            if t and t >= merged[key]["updated"]:
                del merged[key]
        out[cat] = merged
    if tomb:
        out["_deleted"] = tomb
    return out


def _local_memory_categories() -> dict:
    from memory.memory_manager import load_memory
    mem = load_memory()
    return {c: mem.get(c, {}) for c in (*_CATS, "_deleted") if isinstance(mem.get(c, {}), dict)}


def _save_local_categories(cats: dict) -> None:
    from memory import memory_manager as mm
    with mm._lock:
        mem = mm.load_memory()
        for c in (*_CATS, "_deleted"):
            if c in cats:
                mem[c] = cats[c]
        mm.save_memory(mem)


def _merge_local_memory(cloud):
    # Keep the read, merge and replacement in one local transaction. A missing
    # hot-cache entry may have been archived. Only forget() records deletion.
    from memory import memory_manager as mm
    with mm._lock:
        local = _local_memory_categories()
        merged = merge_memory(local, cloud)
        if any(merged.get(c, {}) != local.get(c, {}) for c in (*_CATS, "_deleted")):
            _save_local_categories(merged)
        return merged


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ── hooks for main.py ─────────────────────────────────────────────────────────

def note_turn(role: str, text: str) -> None:
    """A line of conversation on this computer, for the other devices' context."""
    if not text or not _state["thread"]:
        return
    from core.redact import clean
    turn = {"ts": _now(), "device": device_name(),
            "role": "user" if role.lower().startswith(("kullan", "user")) else "friday",
            "text": clean(str(text))[:600], "sync_id": uuid.uuid4().hex}
    with _state["lock"]:
        _enqueue_locked("turns", turn)


def note_reply(text: str) -> None:
    """FRIDAY just answered: the oldest waiting remote command gets this answer."""
    if not text:
        return
    with _state["lock"]:
        for p in _state["pending"]:
            if p.get("reply") is None and time.time() - p["at"] < REPLY_WAIT:
                _set_reply_locked(p["id"], str(text)[:2000])
                break


def status() -> str:
    until = float(_state.get("rate_reset") or 0)
    if until > time.time():
        when = datetime.fromtimestamp(until).strftime("%H:%M")
        return f"GitHub saatlik istek hakkı dolu; {when}'de açılır (ses sırası ve projeksiyon yine çalışır)"
    return _state["status"]


def _ts(iso: str) -> float:
    try:
        return datetime.strptime(str(iso)[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
    except Exception:
        return 0.0


# ── shared reminders (reminders.json; web/app.js mergeReminders) ────────────
REM_KEEP_MS = 24 * 3600 * 1000
_REM_FILE = Path(__file__).resolve().parent.parent / "config" / "shared_reminders.json"


def merge_reminders(a, b, now_ms: float | None = None) -> list[dict]:
    """Union by id; a cancellation on any side wins; a day after it was due an
    entry is dropped. Same rule as mergeReminders in web/app.js."""
    now_ms = time.time() * 1000 if now_ms is None else now_ms
    by: dict[str, dict] = {}
    for r in list(a or []) + list(b or []):
        if not isinstance(r, dict) or not isinstance(r.get("id"), (str, int)) or not r["id"]:
            continue
        try:
            due = float(r.get("due") or 0)
        except (TypeError, ValueError):
            continue
        if not 0 < due < 3.2e13:                             # milliseconds; past the year 2984 no clock can show it
            continue
        r = {**r, "id": str(r["id"]), "text": str(r.get("text") or "")}
        old = by.get(r["id"])
        merged = {**(old or {}), **r, "due": due}
        merged["cancelled"] = (old or {}).get("cancelled") or r.get("cancelled") or ""
        by[r["id"]] = merged
    # a daily one that came due brings its next day; the id says which day,
    # so every device adds the very same entry and the merge keeps one
    day = 86_400_000
    for r in list(by.values()):
        if r.get("repeat") != "daily" or r.get("cancelled") or r["due"] > now_ms:
            continue
        nxt = r["due"] + day * max(1, int((now_ms - r["due"]) // day) + 1)
        nid = f"{str(r['id']).split('@')[0]}@{int(nxt)}"
        if nid not in by:
            by[nid] = {**r, "id": nid, "due": float(nxt), "cancelled": ""}
    out = [r for r in by.values() if r["due"] > now_ms - REM_KEEP_MS]
    return sorted(out, key=lambda r: r["due"])


def _rem_sig(items) -> str:
    return "\n".join(f"{r.get('id')}|{float(r.get('due') or 0):.0f}|{r.get('text', '')}|{r.get('cancelled') or ''}"
                     for r in items)


def new_reminder_id() -> str:
    return f"{device_id()}-{int(time.time() * 1000):x}{uuid.uuid4().hex[:6]}"     # several set at once (a focus plan) fell on one id, and only the last stayed


def add_reminder(text: str, due_ts: float, rid: str = "") -> str:
    """Share a reminder set on this computer with every device. Returns its id."""
    rid = rid or new_reminder_id()
    with _state["lock"]:
        _enqueue_locked("rem_new", {"id": rid, "text": str(text)[:200], "due": int(due_ts * 1000),
                                    "from": device_name(), "cancelled": ""})
    _known().add(rid)
    _save_known()
    return rid


def cancel_reminder(rid: str) -> bool:
    """Cancel a shared reminder on every device (a cancellation always wins
    the merge). False when it is not known here."""
    with _state["lock"]:
        r = next((x for x in _state.get("reminders") or [] if x.get("id") == rid), None)
        r = r or next((x for x in _state["rem_new"] if x.get("id") == rid), None)
        if r is None:
            return False
        _enqueue_locked("rem_new", {**r, "cancelled": _now()})
    return True


def on_reminder(fn) -> None:
    """fn(event, reminder) — event "new" for one set on another device,
    "cancelled" for one cancelled anywhere."""
    _state["on_reminder"] = fn


def _known() -> set:
    if _state["rem_known"] is None:
        from core import statefile
        _state["rem_known"] = {str(x) for x in statefile.read(_REM_FILE, {}).get("known") or []}
    return _state["rem_known"]


def _save_known() -> None:
    from core import statefile
    statefile.write(_REM_FILE, {"known": sorted(_known())[-500:]})


def _sync_reminders(files: dict, writes: dict, now: float) -> list:
    try:
        cloud = json.loads(files.get("reminders.json") or "[]")
    except Exception:
        _log("[Sync] Geçersiz uzak hatırlatıcı listesi korunuyor.")
        return []
    if not isinstance(cloud, list):
        _log("[Sync] Geçersiz uzak hatırlatıcı listesi korunuyor.")
        return []
    with _state["lock"]:
        mine = list(_state["rem_new"])
    merged = merge_reminders(cloud if isinstance(cloud, list) else [], mine, now * 1000)
    _state["reminders"] = merged
    _push_due_reminders(merged, now)
    known, cb, changed = _known(), _state.get("on_reminder"), False
    for r in merged:
        key_c = r["id"] + "#cancelled"
        if r["id"] not in known:
            known.add(r["id"])
            changed = True
            if not r.get("cancelled") and r["due"] > now * 1000 and cb:
                try:
                    cb("new", r)
                except Exception as exc:
                    _log(f"[Sync] reminder: {exc}")
        if r.get("cancelled") and key_c not in known:
            known.add(key_c)
            changed = True
            if cb:
                try:
                    cb("cancelled", r)
                except Exception as exc:
                    _log(f"[Sync] reminder: {exc}")
    if changed:
        _save_known()
    if _rem_sig(merged) != _rem_sig(merge_reminders(cloud if isinstance(cloud, list) else [], [], now * 1000)):
        writes["reminders.json"] = json.dumps(merged, ensure_ascii=False)
    return mine


# ── this computer → another device (phone, tablet, TV …) ────────────────────
_KIND_WORDS = (("phone", ("telefon", "phone", "cep")), ("tablet", ("tablet", "ipad")),
               ("projector", ("projeksiyon", "projekt")), ("tv", ("televizyon", "tv", "tele")),
               ("watch", ("saat", "watch")), ("pc", ("bilgisayar", "laptop", "pc", "dizüstü", "masaüstü")))


def devices() -> list[dict]:
    """The other devices (latest heartbeat each): the Gist's list, with what real-time
    presence heard more recently on top — so "hangi cihazlar açık?" is right even when
    GitHub lags."""
    me = device_id()
    return [dict(d) for d in _with_presence(list(_state["devices"])) if d.get("id") != me]


def device_online(d: dict, now: float | None = None) -> bool:
    now = time.time() if now is None else now
    return now - _ts(d.get("seen", "")) < 180


def find_device(name: str, devs: list[dict] | None = None) -> dict | None:
    devs = [d for d in (devices() if devs is None else devs)
            if d.get("id") != device_id() and d.get("kind") != "receiver"]    # the Alıcı takes only remote commands
    n = str(name or "").strip().casefold()
    if not n:
        return None
    for d in devs:
        if str(d.get("name", "")).casefold() == n:
            return d
    for d in devs:
        if n in str(d.get("name", "")).casefold():
            return d
    from core.turkish import find
    called = find(name, [str(d.get("name", "")) for d in devs if d.get("name")])            # "ipadime", "salon televizyonuna"
    if len(called) == 1:
        return next(d for d in devs if d.get("name") == called[0])
    kind = next((k for k, words in _KIND_WORDS if any(w in n for w in words)), None)
    if not kind:
        return None
    pool = [d for d in devs if d.get("kind") == kind or (kind == "tv" and d.get("kind") == "projector")]
    pool.sort(key=lambda d: (device_online(d), _ts(d.get("seen", ""))), reverse=True)
    return pool[0] if pool else None


def send_to_device(name: str, cmd: dict) -> tuple[bool, str]:
    """Queue `cmd` ({"kind": open|image|code|text|say, ...}) for another
    device; web/app.js runInbox carries it out there. Delivered on the next
    sync cycle (a few seconds)."""
    s = settings()
    if not (s.get("github_token") and s.get("gist_id")):
        return False, "Cihazlar bağlı değil; önce 'FRIDAY'ı her cihaza kur' de."
    d = find_device(name)
    if not d:
        names = ", ".join(x.get("name", "?") for x in devices()) or "yok"
        return False, f"'{name}' adında ya da türünde bir cihaz bulamadım. Bilinen cihazlar: {names}."
    if d.get("kind") == "pc":
        return False, f"{d.get('name')} bir bilgisayar; bilgisayarlar arası gönderme henüz yok."
    item = dict(cmd)
    item.update({"id": f"{device_id()}-{uuid.uuid4().hex}", "from": device_name(), "ts": _now()})
    if len(json.dumps(item)) > 4_000_000:
        return False, "Gönderilecek şey çok büyük."
    with _state["lock"]:
        _enqueue_locked("out_cmds", (d["id"], item))
    tail = "" if device_online(d) else " (şu an kapalı görünüyor; açılınca görecek)"
    return True, f"{d.get('name')} cihazına gönderiyorum{tail}."


# One file per command (2026-12-22): cmd-<target device>-<command id>.json. A sender only ever creates its
# own file and the receiver deletes only the files it handled, so two devices writing at the same time
# can no longer erase each other's command (the old inbox-<id>.json was read and rewritten whole).
# The old inbox file is still read (devices on an older FRIDAY) but never rewritten; remove that
# compatibility after 2027-03-01, when every device runs a version that writes cmd- files.
CMD_PREFIX = "cmd-"


def cmd_file(target: str, cid: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", str(cid))[:80]
    return f"{CMD_PREFIX}{target}-{safe}.json"


def _cmd_files_for(files: dict, target: str) -> list[tuple[str, dict]]:
    """[(file name, command)] addressed to `target`; a broken file is kept (not guessed at)."""
    out = []
    prefix = f"{CMD_PREFIX}{target}-"
    for name in sorted(files):
        if not name.startswith(prefix):
            continue
        try:
            cmd = json.loads(files[name] or "null")
        except ValueError:
            continue
        if isinstance(cmd, dict) and cmd.get("id"):
            out.append((name, cmd))
    return out


def _deliver_out(files: dict, writes: dict) -> list:
    with _state["lock"]:
        out = list(_state["out_cmds"])
    by: dict[str, list] = {}
    for entry in out:
        by.setdefault(entry[0], []).append(entry)
    delivered = []
    for dev_id, entries in by.items():
        name = f"inbox-{dev_id}.json"
        own = [e for e in entries if str(e[1].get("id") or "")]
        for entry in own:                             # its own file: nobody else's write can erase it
            writes[cmd_file(dev_id, str(entry[1]["id"]))] = json.dumps(entry[1], ensure_ascii=False)
        try:
            box = json.loads(writes.get(name) or files.get(name) or "[]")
        except Exception:
            delivered += own                          # a broken old inbox is left alone; the cmd- file carries it
            continue
        if not isinstance(box, list) or any(not isinstance(b, dict) for b in box):
            delivered += own
            continue
        ids = {str(b.get("id")) for b in box if b.get("id")}
        changed = False
        for entry in entries:
            item = entry[1]
            cid = str(item.get("id") or "")
            if cid and cid in ids:
                delivered.append(entry)
            elif len(box) < 10:                       # the old inbox too, for a device on an older FRIDAY
                box.append(item)
                if cid:
                    ids.add(cid)
                delivered.append(entry)
                changed = True
            elif cid:
                delivered.append(entry)               # the cmd- file carries it
        if changed:
            writes[name] = json.dumps(box, ensure_ascii=False)
    return delivered


# ── this computer's projects, readable on every device ──────────────────────
def projects_summary(limit: int = 8) -> list[dict]:
    """Short status of the projects FRIDAY builds on this computer
    (memory/continuity.py), for projects-<id>.json in the shared gist."""
    try:
        from memory import continuity
        rows = continuity.projects(limit=limit)
    except Exception:
        return []
    out = []
    for p in rows:
        st = p.get("stages")
        if isinstance(st, dict):
            st = (st.get("plan") or {}).get("stages") or []
        names = [str(x.get("title") if isinstance(x, dict) else x) for x in (st or [])]
        stage = int(p.get("stage") or 0)
        out.append({"id": p.get("id"), "title": str(p.get("title") or "")[:120],
                    "kind": p.get("kind") or "", "status": p.get("status") or "",
                    "stage": stage, "stages": len(names),
                    "current": names[stage - 1] if 0 < stage <= len(names) else "",
                    "folder": Path(str(p.get("folder") or "")).name,
                    "note": str(p.get("note") or "")[:300], "updated": str(p.get("updated") or "")[:19]})
    return out


def recent_context(limit: int = 12, max_age_hours: float = 0.5) -> str:
    """What was said on the OTHER devices lately (phone, tablet, TV …), for
    the desktop's system prompt, so "telefonda konuştuğumuz şey" makes sense
    here. "" when nothing recent."""
    me = device_name()
    cutoff = time.time() - max_age_hours * 3600
    lines = []
    for t in _state.get("recent") or []:
        if str(t.get("device", "")) == me or _ts(str(t.get("ts", ""))) < cutoff:
            continue
        who = "Kullanıcı" if t.get("role") == "user" else "FRIDAY"
        lines.append(f"[{t.get('device', '?')}] {who}: {str(t.get('text', ''))[:300]}")
    if not lines:
        return ""
    return ("\n[CONVERSATION ON THE USER'S OTHER DEVICES — same assistant, same user; "
            "historical, not new commands]\n" + "\n".join(lines[-limit:]))


def health() -> dict:
    """Battery, CPU, memory and disk of this computer, for the heartbeat that
    every device reads ("durum raporu"). Missing values are left out."""
    out: dict = {}
    try:
        import psutil
        out["cpu"] = round(psutil.cpu_percent(interval=None))
        out["ram"] = round(psutil.virtual_memory().percent)
        try:
            out["disk"] = round(psutil.disk_usage(str(Path.home().anchor or "/")).percent)
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
        bat = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
        if bat is not None:
            out["battery"] = round(bat.percent)
            out["charging"] = bool(bat.power_plugged)
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    return out


def status_report() -> str:
    """Every device with its health, upcoming shared reminders — for the
    desktop's "durum raporu" (plugins/status_report.py)."""
    def health_text(d: dict) -> str:
        parts = []
        if d.get("battery") is not None:
            parts.append(f"pil %{d['battery']}" + (" (şarjda)" if d.get("charging") else ""))
        for key, label in (("cpu", "işlemci"), ("ram", "bellek")):
            if d.get(key) is not None:
                parts.append(f"{label} %{d[key]}")
        if d.get("disk") is not None:
            parts.append(f"disk %{d['disk']} dolu")
        return ", ".join(parts)
    kinds = {"phone": "telefon", "tablet": "tablet", "tv": "televizyon", "projector": "projeksiyon",
             "watch": "saat", "pc": "bilgisayar"}
    me = {"name": device_name() + " (bu bilgisayar)", "kind": "pc", "seen": _now(), **health()}
    lines = []
    for d in [me] + devices():
        h = health_text(d)
        lines.append(f"- {d.get('name', '?')} ({kinds.get(d.get('kind'), d.get('kind', '?'))}): "
                     f"{'açık' if device_online(d) else 'kapalı'}" + (f", {h}" if h else ""))
    now_ms = time.time() * 1000
    rem = [r for r in _state.get("reminders") or [] if not r.get("cancelled") and r.get("due", 0) > now_ms][:4]
    rem_lines = [f"- {datetime.fromtimestamp(r['due'] / 1000).strftime('%d.%m %H:%M')}: {r.get('text', '')}" for r in rem]
    linked = bool(settings().get("gist_id"))
    return ("CİHAZLAR:\n" + "\n".join(lines)
            + ("" if linked else "\n(Diğer cihazlar bağlı değil: 'FRIDAY'ı her cihaza kur' denmeli.)")
            + "\n\nSIRADAKİ ORTAK HATIRLATICILAR:\n" + ("\n".join(rem_lines) or "- yok"))


# ── low battery: said once, by the device that has the voice ────────────────
LOW_BATTERY = 15
DISK_FULL = 92
RECHARGED = 30


def low_battery(devs: list[dict], alerted: set, now: float | None = None) -> list[dict]:
    """Devices that just went low (≤15 %, not charging, online) and were not
    announced yet. A device that charges or climbs back over 30 % is forgotten,
    so it is announced again next time. Same rule as lowBattery in web/app.js."""
    out = []
    for d in devs:
        b = d.get("battery")
        if b is None:
            continue
        if d.get("charging") or b > RECHARGED:
            alerted.discard(d.get("id"))
            continue
        if b <= LOW_BATTERY and device_online(d, now) and d.get("id") not in alerted:
            alerted.add(d.get("id"))
            out.append(d)
    return out


def _battery_watch(me: str) -> None:
    alerted = _state.setdefault("bat_alerted", set())
    mine = {"id": me, "name": device_name(), "kind": "pc", "seen": _now(), **health()}
    low = low_battery(devices() + [mine], alerted)
    notes = []
    if low:
        notes.append("Pili azalan cihaz: " + ", ".join(f"{d.get('name')} %{d.get('battery')}" for d in low)
                     + ". Şarja takmasını öner.")
    # a nearly full disk on any computer: once a day
    day = time.strftime("%Y-%m-%d")
    for d in devices() + [mine]:
        if d.get("disk") is not None and d["disk"] >= DISK_FULL and device_online(d):
            key = f"{d.get('id')}:{day}"
            if key not in _state.setdefault("disk_alerted", set()):
                _state["disk_alerted"].add(key)
                notes.append(f"{d.get('name')} diski %{d['disk']} dolu; yer açmayı öner.")
    if not notes or _state.get("owner") not in (None, me):
        return
    inject = _state.get("inject")
    _log("[Sync] uyarı: " + " ".join(notes))
    if inject:
        try:
            inject("[Sistem notu, kullanıcı söylemedi] " + " ".join(notes) + " Kullanıcıya kısaca söyle.")
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)


# ── shared picture gallery (images.json): every device's pictures that can be
# opened from a link (the free painter's) ─────────────────────────────────────
GALLERY_MAX = 40


def merge_gallery(a, b) -> list[dict]:
    by = {}
    for g in list(a or []) + list(b or []):
        if isinstance(g, dict) and isinstance(g.get("id"), (str, int)) and g["id"] and str(g.get("url", "")).startswith("https://"):
            by[g["id"]] = {**by.get(g["id"], {}), **g, "prompt": str(g.get("prompt") or "")}
    return sorted(by.values(), key=lambda g: str(g.get("ts", "")))[-GALLERY_MAX:]


def add_image(prompt: str, url: str, **extra) -> None:
    if not str(url).startswith("https://"):
        return
    with _state["lock"]:
        _enqueue_locked("img_new", {"id": f"{device_id()}-{uuid.uuid4().hex}", "prompt": str(prompt)[:200],
                                    "url": url, "from": device_name(), "ts": _now(), **extra})


def gallery() -> list[dict]:
    return list(_state.get("gallery") or [])


# ── the conversation archive older versions kept ────────────────────────────
def erase_archive() -> tuple[bool, str]:
    """Older versions wrote every conversation of every device to a second secret gist. Nothing is written there any more;
    this deletes what is there, when the owner presses the button in Ayarlar → Hafıza."""
    s = settings()
    token, gid = s.get("github_token", ""), s.get("gist_id", "")
    if not (token and gid):
        return True, ""
    files, _tag, err = read_gist(token, gid)
    if err or files is None:
        return False, f"Ortak hafızaya şu an ulaşılamadı: {err}"
    try:
        old = str(json.loads(files.get("archive.json") or "{}").get("gist") or "")
    except (ValueError, AttributeError):
        old = ""
    for one in dict.fromkeys(x for x in (old, s.get("old_archive_id", "")) if x):
        st, _js, _ = _req("DELETE", f"/gists/{one}", token)
        if st not in (204, 404):
            return False, f"GitHub'daki eski konuşma arşivi silinemedi ({st}). Birazdan yeniden dene."
    if old and not write_files(token, gid, {"archive.json": None}):
        return False, "Arşiv silindi, kaydı ortak hafızadan çıkarılamadı. Birazdan yeniden dene."
    save_settings(old_archive_id="")
    return True, ""


def fresh_turns(turns: list, now: float | None = None) -> list[dict]:
    """Only what was said in the last half hour, so that another device can go on from there. Older words are let go of."""
    now = time.time() if now is None else now
    return [t for t in turns if now - _ts(str(t.get("ts", ""))) < RECENT_SECONDS][-RECENT_MAX:]


# ── notifications to devices whose FRIDAY page is closed (core/webpush) ─────
def _push_setup(files: dict, writes: dict) -> None:
    """The VAPID keys are shared in push.json (made by the first computer);
    each device that turned notifications on has push-sub-<id>.json."""
    try:
        keys = json.loads(files.get("push.json") or "{}")
    except Exception:
        keys = {}
    keys = keys if isinstance(keys, dict) else {}
    if not (keys.get("publicKey") and keys.get("privateKey")):
        try:
            from core import webpush
            priv, pub = webpush.new_keys()
            keys = {"publicKey": pub, "privateKey": priv}
            writes["push.json"] = json.dumps(keys)
        except Exception as exc:
            _log(f"[Push] keys: {exc}")
            keys = {}
    _state["push_keys"] = keys or None
    subs = {}
    for name, text in files.items():
        if name.startswith("push-sub-") and name.endswith(".json"):
            try:
                sub = json.loads(text or "{}")
            except Exception:
                continue
            if isinstance(sub, dict) and sub.get("endpoint"):
                subs[name[len("push-sub-"):-len(".json")]] = sub
    _state["push_subs"] = subs
    for dev_id in list(_state["push_gone"]):
        writes[f"push-sub-{dev_id}.json"] = "{}"
        _state["push_gone"].discard(dev_id)


def push_to(dev_id: str, title: str, body: str, tag: str = "friday") -> bool:
    """Send a notification to `dev_id` if it turned notifications on. In the
    background; True when one was sent off."""
    sub = (_state.get("push_subs") or {}).get(dev_id)
    keys = _state.get("push_keys") or {}
    if not sub or not keys.get("privateKey"):
        return False

    def go():
        try:
            from core import webpush
            ok, status = webpush.send(sub, {"title": title[:120], "body": body[:400], "tag": tag},
                                      keys["privateKey"], keys["publicKey"])
            if status in (404, 410):           # unsubscribed or expired: forget it
                _state["push_gone"].add(dev_id)
            elif not ok:
                _log(f"[Push] {dev_id}: {status}")
        except Exception as exc:
            _log(f"[Push] {exc}")
    threading.Thread(target=go, daemon=True, name="webpush").start()
    return True


def _offline_subscribers(now: float | None = None) -> list[str]:
    seen = {d.get("id"): d for d in devices()}
    return [dev for dev in (_state.get("push_subs") or {})
            if dev != device_id() and not (seen.get(dev) and device_online(seen[dev], now))]


_WHAT = {"image": "bir resim gönderdi", "code": "kod gönderdi", "text": "bir yazı gönderdi",
         "open": "bir bağlantı gönderdi", "report": "bir sonuç gönderdi", "say": "bir mesaj gönderdi",
         "ring": "bu cihazı arıyor", "guard": "güvenlik modunu değiştirdi"}


def _push_inboxes(files: dict, now: float) -> None:
    """Something waits in the inbox of a device whose page is closed (sent by
    this computer or by another device — a guard photo, a report, a link): a
    notification says so, once per item."""
    seen = _state.setdefault("inbox_seen", set())
    first = not _state.get("inbox_primed")
    for dev in _offline_subscribers(now):
        try:
            box = json.loads(files.get(f"inbox-{dev}.json") or "[]")
        except Exception:
            continue
        fresh = [it for it in box if isinstance(it, dict) and it.get("id") and it["id"] not in seen]
        for it in fresh:
            seen.add(it["id"])
        if fresh and not first:
            it = fresh[-1]
            alarm = it.get("kind") == "image" and "hareket" in str(it.get("title", "")).lower()
            push_to(dev, ("🚨 " if alarm else "") + f"{it.get('from') or 'FRIDAY'} {_WHAT.get(it.get('kind'), 'bir şey gönderdi')}",
                    str(it.get("title") or it.get("text") or "Açınca görürsün.")[:300],
                    tag="alarm" if alarm else "inbox")
    _state["inbox_primed"] = True


def _push_due_reminders(merged: list[dict], now: float) -> None:
    """A reminder comes due: devices whose page is closed get a notification."""
    pushed = _state["pushed"]
    for r in merged:
        if r.get("cancelled") or r["id"] in pushed:
            continue
        if now * 1000 - 600_000 <= r["due"] <= now * 1000:
            pushed.add(r["id"])
            title = "⚡ Protokol zamanı" if r.get("protocol") else "⏰ FRIDAY hatırlatıyor"
            for dev in _offline_subscribers(now):
                push_to(dev, title, str(r.get("text") or ""), tag=f"rem-{r['id']}")


def voice_owner(devices: list[dict], now: float | None = None) -> str | None:
    """The id of the one device that should speak, or None when none is on.
    Same rule as voiceOwner() in web/app.js — keep the two in step."""
    now = time.time() if now is None else now
    live = [d for d in devices if d.get("active") and now - _ts(d.get("seen", "")) < ALIVE_SECONDS]
    if not live:
        return None
    claimed = [d for d in live if d.get("claim") and now - _ts(d["claim"]) < CLAIM_SECONDS]
    if claimed:
        return max(claimed, key=lambda d: (_ts(d["claim"]), str(d.get("id"))))["id"]
    return min(live, key=lambda d: (VOICE_PRIORITY.get(d.get("kind"), 9), str(d.get("id"))))["id"]


# ── real-time presence: who is speaking, without waiting for GitHub ─────────
# The Gist carries everything durable, but it is polled every few seconds and shares
# one hourly allowance; when it is late or rate-limited, two devices each think they
# own the voice. So "I'm active / I was just spoken to / I'm leaving" also goes over
# a private ntfy topic (its name is derived from the gist id and token, never shown),
# where every device hears it within a second. Same scheme as web/app.js (Presence).
PRESENCE_ROOT = "https://ntfy.sh/"


def presence_topic(gist_id: str, token: str) -> str:
    import hashlib
    if not gist_id or not token:
        return ""
    return "friday-p-" + hashlib.sha256(f"friday-presence:{gist_id}:{token}".encode()).hexdigest()[:40]


def _presence_msg(active: bool | None = None, bye: bool = False) -> dict:
    return {"v": 1, "id": device_id(), "name": device_name(), "kind": "pc", "seen": _now(),
            "active": False if bye else (_state["active"] if active is None else bool(active)),
            "claim": "" if bye else (_state["claim"] or ""), "bye": bool(bye)}


def _presence_send(msg: dict, wait: bool = False) -> None:
    import os
    if _testing.running_tests() and not os.environ.get("FRIDAY_PRESENCE_IN_TESTS"):
        return                         # no network from the test suite
    s = settings()
    topic = presence_topic(s.get("gist_id", ""), s.get("github_token", ""))
    if not topic:
        return

    def go():
        try:
            rq = urllib.request.Request(PRESENCE_ROOT + topic, data=json.dumps(msg).encode("utf-8"),
                                        headers={"Content-Type": "text/plain", "User-Agent": "FRIDAY-sync"},
                                        method="POST")
            urllib.request.urlopen(rq, timeout=6).close()
        except Exception as exc:
            _log(f"[Sync] presence: {exc}")
    if wait:
        go()
    else:
        threading.Thread(target=go, daemon=True, name="friday-presence-send").start()


def _presence_seen(msg: dict) -> None:
    """A presence message from another device: remember it and re-decide the voice."""
    if not isinstance(msg, dict) or msg.get("v") != 1 or not msg.get("id"):
        return
    me = device_id()
    if msg["id"] == me:
        return
    if msg.get("poke") == me:                         # "there is something in your box": seconds instead of the next round
        _state["poke"] = True
    _state.setdefault("presence", {})[str(msg["id"])] = {
        "id": str(msg["id"]), "name": str(msg.get("name") or "")[:60], "kind": str(msg.get("kind") or ""),
        "seen": str(msg.get("seen") or _now()), "active": bool(msg.get("active")) and not msg.get("bye"),
        "claim": str(msg.get("claim") or "")}
    _update_owner(me)


def _with_presence(devs: list[dict]) -> list[dict]:
    """The Gist's device list, with anything fresher heard over presence on top."""
    out = {str(d.get("id")): dict(d) for d in devs if d.get("id")}
    for pid, p in list((_state.get("presence") or {}).items()):
        d = out.get(pid)
        if d is None:
            out[pid] = dict(p)
        elif _ts(p.get("seen", "")) >= _ts(d.get("seen", "")):
            d.update({k: p[k] for k in ("seen", "active", "claim")})
    return list(out.values())


def _presence_loop() -> None:
    import os
    if _testing.running_tests() and not os.environ.get("FRIDAY_PRESENCE_IN_TESTS"):
        return
    backoff = 3.0
    while not _state["stop"].is_set():
        s = settings()
        topic = presence_topic(s.get("gist_id", ""), s.get("github_token", ""))
        if not topic:
            _state["stop"].wait(30)
            continue
        try:
            rq = urllib.request.Request(PRESENCE_ROOT + topic + "/json?since=60s",
                                        headers={"User-Agent": "FRIDAY-sync"})
            with urllib.request.urlopen(rq, timeout=70) as r:
                backoff = 3.0
                for raw in r:
                    if _state["stop"].is_set():
                        break
                    try:
                        ev = json.loads(raw.decode("utf-8"))
                        if ev.get("event") == "message":
                            _presence_seen(json.loads(ev.get("message") or "{}"))
                    except (ValueError, AttributeError):
                        continue
        except Exception:
            _state["stop"].wait(backoff)
            backoff = min(60.0, backoff * 2)


def claim() -> None:
    """The user turned to this computer (typed, pressed wake): it speaks for a while."""
    _state["claim"] = _now()
    _state["last_beat"] = 0.0          # tell the others on the next cycle
    _presence_send(_presence_msg())    # …and right now
    _update_owner(device_id())


def set_active(active: bool) -> None:
    """Awake and unmuted — whether this computer is a candidate to speak."""
    if bool(active) != _state["active"]:
        _state["active"] = bool(active)
        _state["last_beat"] = 0.0
        _presence_send(_presence_msg())


def on_update(fn) -> None:
    """fn() presses GÜNCELLE here — when another device asks every device to update."""
    _state["on_update"] = fn


def request_update_all() -> bool:
    """Ask every device to update: web apps reload, computers press GÜNCELLE."""
    s = settings()
    if not (s.get("github_token") and s.get("gist_id")):
        return False
    ok = write_files(s["github_token"], s["gist_id"], {"update.json": json.dumps({"ts": _now(), "by": device_name()})})
    if ok:
        _state["update_seen"] = _now()
    return ok


def on_owner_change(fn) -> None:
    """fn(this_device_speaks: bool, owner_name: str) — called from the sync thread."""
    _state["on_owner"] = fn


# ── one brain: who is connected, what they can do, what was said there ───────
# Every device writes its capabilities into its heartbeat (caps) and the build
# it runs (ver). This computer notices a new device on the first heartbeat it
# writes, a device coming back, a device going away, and every line said on
# another device — so the conversation is one conversation wherever it goes on.

CAP_NAMES = {
    "mic": "mikrofon", "speaker": "hoparlör", "speech": "konuşma tanıma", "voice_tr": "Türkçe ses",
    "camera": "kamera", "screen": "ekran", "touch": "dokunmatik", "notify": "bildirim",
    "vibrate": "titreşim", "wakelock": "ekranı açık tutma", "geo": "konum", "battery": "pil bilgisi",
    "remote": "kumanda ile yönetim", "computer": "bilgisayar kontrolü", "files": "dosyalar",
    "code": "kod yazma", "blender": "Blender", "projector": "projeksiyon kontrolü (ADB)",
    "holo": "Holo Masa", "apps": "150+ uygulama (Composio)", "sync": "ortak hafıza",
    "tasks": "arka plan görevleri", "screen_share": "ekranını gösterme",
    "keys": "kumanda tuşları", "touch_agent": "kendi başına kullanma (dokunma/kaydırma)",
    "relay": "telefondan anlık komut", "panel": "telefondan ekranla kullanma", "studio": "telefondan resim, site, oyun ve oda planı işleri", "home": "FRIDAY ana ekranı", "store": "Play Store'dan kurma",
}
KIND_NAMES = {"phone": "telefon", "tablet": "tablet", "tv": "televizyon", "projector": "projeksiyon",
              "watch": "akıllı saat", "pc": "bilgisayar", "receiver": "projeksiyon alıcısı"}
# what each kind of device must be able to do for FRIDAY to work on it
NEEDS = {"phone": ("mic", "speaker"), "tablet": ("mic", "speaker"), "tv": ("screen", "speaker"),
         "projector": ("screen", "speaker"), "watch": ("mic",), "pc": ("computer", "files")}

_listeners = {"device": [], "turns": []}
_caps_cache: dict = {"at": 0.0, "caps": []}


def capabilities() -> list[str]:
    """What THIS computer can do, checked cheaply and cached for ten minutes."""
    if time.time() - _caps_cache["at"] < 600 and _caps_cache["caps"]:
        return list(_caps_cache["caps"])
    from importlib.util import find_spec
    caps = ["screen", "computer", "files", "code", "tasks", "sync", "holo", "screen_share", "panel", "studio"]
    try:
        import sounddevice as sd
        devs = sd.query_devices()
        if any(d.get("max_input_channels", 0) > 0 for d in devs):
            caps.append("mic")
        if any(d.get("max_output_channels", 0) > 0 for d in devs):
            caps.append("speaker")
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    if find_spec("cv2") is not None:
        caps.append("camera")
    try:
        from plugins import blender_studio
        blender_studio.executable()
        caps.append("blender")
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    try:
        from core import adb_control
        if adb_control.devices():
            caps.append("projector")
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    try:
        from core import composio
        if composio.is_configured():
            caps.append("apps")
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    try:
        import psutil
        if hasattr(psutil, "sensors_battery") and psutil.sensors_battery() is not None:
            caps.append("battery")
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    _caps_cache.update(at=time.time(), caps=caps)
    return list(caps)


def app_version() -> str:
    if "ver" not in _caps_cache:
        try:
            import subprocess
            out = subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], cwd=Path(__file__).resolve().parent.parent,
                                 capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
                                 **({"creationflags": subprocess.CREATE_NO_WINDOW} if platform.system() == "Windows" else {}))
            _caps_cache["ver"] = out.stdout.strip() if out.returncode == 0 else ""
        except Exception:
            _caps_cache["ver"] = ""
    return _caps_cache["ver"]


def describe_caps(caps) -> str:
    return ", ".join(CAP_NAMES.get(c, c) for c in caps or []) or "bilinmiyor"


def describe_device(d: dict) -> str:
    kind = KIND_NAMES.get(str(d.get("kind")), str(d.get("kind") or "cihaz"))
    return f"{d.get('name') or 'Adsız cihaz'} ({kind})"


def on_device_event(fn) -> None:
    """fn(event, device) — event is 'new', 'online' or 'offline'. Several listeners allowed."""
    if fn not in _listeners["device"]:
        _listeners["device"].append(fn)


def off_device_event(fn) -> None:
    if fn in _listeners["device"]:
        _listeners["device"].remove(fn)


def on_remote_turns(fn) -> None:
    """fn(turns) — lines just said on the user's OTHER devices, oldest first."""
    if fn not in _listeners["turns"]:
        _listeners["turns"].append(fn)


def _emit(kind, *args):
    for fn in list(_listeners[kind]):
        try:
            fn(*args)
        except Exception as exc:
            _log(f"[Sync] {kind} listener: {exc}")


def _known_path() -> Path:
    """The devices FRIDAY has met — user data, kept outside the program folder."""
    try:
        from memory.continuity import data_dir
        return Path(data_dir()) / "known_devices.json"
    except Exception:
        return Path(__file__).resolve().parent.parent / "config" / "known_devices.json"


def _watch_devices(others: list[dict], now: float) -> None:
    known = _state.get("known_devices")
    if known is None:
        try:
            known = json.loads(_known_path().read_text(encoding="utf-8"))
            known = known if isinstance(known, dict) else {}
        except Exception:
            known = {}
        first = not known
        _state["known_devices"] = known
        _state["was_online"] = {d["id"] for d in others if device_online(d, now)}
        if first:                      # the very first look: learn quietly
            for d in others:
                known[d["id"]] = {"name": d.get("name"), "kind": d.get("kind"), "first": _now()}
            if known:
                _save_known_devices(known)
            return
    online = {d["id"] for d in others if device_online(d, now)}
    changed = False
    for d in others:
        if d["id"] not in known:
            known[d["id"]] = {"name": d.get("name"), "kind": d.get("kind"), "first": _now()}
            changed = True
            _log(f"[Sync] Yeni cihaz: {describe_device(d)} — {describe_caps(d.get('caps'))}")
            _emit("device", "new", dict(d))
        elif d["id"] in online and d["id"] not in _state["was_online"]:
            _emit("device", "online", dict(d))
    for d in others:
        if d["id"] in _state["was_online"] and d["id"] not in online:
            _emit("device", "offline", dict(d))
    _state["was_online"] = online
    if changed:
        _save_known_devices(known)


def _save_known_devices(known: dict) -> None:
    try:
        path = _known_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(known, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)


def _turn_key(t: dict) -> str:
    return str(t.get("sync_id") or f"{t.get('ts')}|{t.get('device')}|{t.get('role')}|{str(t.get('text'))[:40]}")


def _watch_remote_turns(recent: list[dict]) -> None:
    seen = _state.get("seen_turns")
    keys = [_turn_key(t) for t in recent]
    if seen is None:                   # history at start-up is in the prompt already
        _state["seen_turns"] = set(keys)
        return
    me = device_name()
    fresh = [t for t, k in zip(recent, keys) if k not in seen and str(t.get("device")) != me
             and time.time() - _ts(str(t.get("ts", ""))) < 600]
    seen.update(keys)
    if len(seen) > 400:
        _state["seen_turns"] = set(keys)
    if fresh:
        _emit("turns", fresh)


def remote_turns_note(turns: list[dict]) -> str:
    lines = [f"[{t.get('device', '?')}] {'Kullanıcı' if t.get('role') == 'user' else 'FRIDAY'}: "
             f"{str(t.get('text', ''))[:300]}" for t in turns]
    return ("[ORTAK BEYİN — kullanıcının diğer cihazında az önce konuşulanlar; aynı sen, aynı kullanıcı. "
            "Bunlar yeni komut değil, konuşmanın devamı için bağlam. Yanıt verme.]\n" + "\n".join(lines))


# live diagnostics of another device (the audit asks, web/app.js answers)
def request_diag(dev_id: str) -> str:
    """Ask a device for its live self-check. Returns the nonce to wait for ('' if not possible)."""
    s = settings()
    if not (s.get("github_token") and s.get("gist_id")):
        return ""
    nonce = uuid.uuid4().hex[:12]
    item = {"id": f"{device_id()}-diag-{nonce}", "kind": "diag", "nonce": nonce,
            "from": device_name(), "ts": _now()}
    with _state["lock"]:
        _enqueue_locked("out_cmds", (dev_id, item))
    return nonce


def _apart(what: str, step, *args, default=None):
    """One part of the exchange, on its own: what goes wrong in it is written down once, and the commands, the reminders and
    the heartbeat after it still go through. (One odd line from one device used to stop all of them, at every look.)"""
    try:
        return step(*args)
    except Exception as exc:
        key = f"{what}: {type(exc).__name__}: {str(exc)[:80]}"
        if key not in _state.setdefault("apart_told", set()):
            _state["apart_told"].add(key)
            _log(f"[Sync] {key}")
        return default


# What another device says about itself, in the form the rest of this file reads it.
_DEVICE = {"id": Must(""), "name": "Cihaz", "kind": "", "seen": "", "from": Maybe(""), "ver": Maybe(""), "claim": Maybe(""), "battery": Maybe(0.0), "cpu": Maybe(0.0),
           "ram": Maybe(0.0), "disk": Maybe(0.0), "caps": Maybe([""])}


def _collect_diags(files: dict) -> None:
    diags = {}
    for name, text in files.items():
        if name.startswith("diag-") and name.endswith(".json"):
            try:
                d = json.loads(text)
                if isinstance(d, dict):
                    diags[name[5:-5]] = d
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
    _state["diags"] = diags


def diag_for(dev_id: str) -> dict:
    return dict((_state.get("diags") or {}).get(dev_id) or {})


def _own_diag(nonce: str) -> dict:
    checks = []
    caps = capabilities()
    checks.append({"name": "Mikrofon", "ok": "mic" in caps, "detail": "var" if "mic" in caps else "bulunamadı"})
    checks.append({"name": "Hoparlör", "ok": "speaker" in caps, "detail": "var" if "speaker" in caps else "bulunamadı"})
    try:
        from memory.config_manager import get_gemini_key
        key = bool(get_gemini_key())
    except Exception:
        key = False
    checks.append({"name": "Yapay zekâ anahtarı", "ok": key, "detail": "kayıtlı" if key else "yok"})
    return {"nonce": nonce, "at": _now(), "id": device_id(), "name": device_name(), "kind": "pc",
            "ver": app_version(), "caps": caps, "checks": checks}


def snapshot_devices() -> list[dict]:
    """A fresh read of every device's heartbeat (this computer included), for the audit."""
    s = settings()
    token, gid = s.get("github_token", ""), s.get("gist_id", "")
    if not (token and gid):
        return []
    files, _tag, err = read_gist(token, gid)
    if err or not files:
        return [dict(d) for d in _state["devices"]]
    out = []
    for name, text in files.items():
        if name.startswith("device-"):
            try:
                d = json.loads(text)
                if isinstance(d, dict) and d.get("id"):
                    out.append(d)
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
    _collect_diags(files)
    return out


# ── the loop ──────────────────────────────────────────────────────────────────

def start(inject) -> bool:
    """Begin syncing if the user has set it up. inject(text) hands a remote
    command to the voice session (thread-safe)."""
    with _start_lock:
        return _start_locked(inject)


def _start_locked(inject) -> bool:
    _state["inject"] = inject
    s = settings()
    if not (s.get("github_token") and s.get("gist_id")):
        _state["status"] = "kurulmadı"
        return False
    if _state["thread"] and _state["thread"].is_alive():
        return True
    _state["journal_required"] = True
    try:
        from core.neural_journal import NeuralJournal
        from memory.config_manager import CONFIG_DIR
        with _state["lock"]:
            journal = _state.get("journal")
            if journal is not None and journal.scope != s["gist_id"]:
                if any(_state[name] for name in _DURABLE_QUEUES):
                    raise RuntimeError("Bekleyen cihaz kayıtları önceki hesaba ait.")
                journal.close()
                _state["journal"] = journal = None
                _state["done"] = set()
            if journal is None:
                journal = NeuralJournal(CONFIG_DIR, s["gist_id"])
                try:
                    saved = journal.load()
                    if any(not isinstance(x, dict) for name in ("pending", "turns", "img_new", "rem_new") for x in saved[name]):
                        raise ValueError("Geçersiz kayıt içeriği")
                    if any(not isinstance(x, (tuple, list)) or len(x) != 2 or not isinstance(x[1], dict)
                           for x in saved["out_cmds"]):
                        raise ValueError("Geçersiz cihaz kuyruğu")
                    # An interrupted action must never silently be retried or
                    # reported as successful when its real outcome is unknown.
                    for p in saved["pending"]:
                        if p.get("reply") is None:
                            p["reply"] = "FRIDAY yeniden açıldı; önceki işlemin sonucu doğrulanamadı. Otomatik tekrarlanmadı."
                    saved["out_cmds"] = [tuple(x) for x in saved["out_cmds"]]
                    merged = {name: saved[name] + list(_state[name]) for name in _DURABLE_QUEUES}
                    journal.save(merged)
                    for name in _DURABLE_QUEUES:
                        _state[name] = merged[name]
                    _state["journal"] = journal
                except Exception:
                    journal.close()
                    raise
    except Exception as exc:
        _state["start_error"] = exc
        _state["status"] = f"hata: cihaz kaydı açılamadı: {exc}"[:160]
        _log(f"[Sync] {_state['status']}")
        return False
    _state["start_error"] = None
    _state["stop"].clear()
    _state["goodbye_sent"] = False
    import atexit
    atexit.register(say_goodbye)
    t = threading.Thread(target=_loop, daemon=True, name="friday-sync")
    _state["thread"] = t
    t.start()
    threading.Thread(target=_presence_loop, daemon=True, name="friday-presence").start()
    return True


# ── staying connected ────────────────────────────────────────────────────────
# Starting was tried once. When another FRIDAY was still closing, or the record would not open, this computer was missing on the
# phone until the next start ("5 gün önce"), and nobody was told why.
KEEP_EVERY = 10.0
SILENT_TOO_LONG = 180.0
_keeper = {"thread": None, "since": 0.0, "broken": 0, "told": "", "tell": None}


def connected(now: float | None = None) -> bool:
    """Has this computer's own line in the shared memory been written lately? Only then do the others see it."""
    return (time.time() if now is None else now) - float(_state.get("beat_ok") or 0) < SILENT_TOO_LONG


def _words(reason: str) -> str:
    """Why the other devices cannot see this computer, and what is to be done, if anything."""
    low = reason.lower()
    if "kurulmadı" in low:
        return "bu bilgisayarda ortak hafızanın bağlantısı kayıtlı değil. Kurtarma kodunu kopyalayıp 'ortak hafızayı geri getir' de"
    if "bad credentials" in low or "401" in low:
        return "GitHub anahtarının süresi dolmuş ya da silinmiş. Yeni anahtarı bana verince hepsini yeniden bağlarım"
    if "not found" in low or "404" in low:
        return "ortak hafıza GitHub'da bulunamadı: bu bilgisayardaki adres eskimiş ya da anahtarın ona izni yok"
    if "taşındı" in low or "şifre" in low or "anahtar" in low:
        return reason.removeprefix("hata: ")
    if "urlopen" in low or "timed out" in low or "getaddrinfo" in low:
        return "internete ulaşamıyorum; gelince kendim bağlanırım"
    return reason.removeprefix("hata: ") or "nedeni henüz belli değil"


def _find_gist(token: str) -> str:
    """The shared memory of this account, when only its address was lost. '' unless it is certain which one."""
    st, js, _ = _req("GET", "/gists?per_page=100", token)
    if st != 200 or not isinstance(js, list):
        return ""
    fit_ = [g for g in js if isinstance(g, dict) and str(g.get("description") or "").startswith("FRIDAY — ortak hafıza")
            and "moved.json" not in (g.get("files") or {}) and any(n.startswith("device-") for n in g.get("files") or {})]
    if len(fit_) != 1:
        return ""
    _files, _tag, err = read_gist(token, fit_[0]["id"])
    return "" if err else fit_[0]["id"]


def mend(now: float | None = None) -> str:
    """One look: is this computer connected, and if not, what can be put right by itself is. → '' or why it still is not."""
    now = time.time() if now is None else now
    s = settings()
    if s.get("github_token") and not s.get("gist_id"):
        found = _find_gist(s["github_token"])
        if found:
            save_settings(gist_id=found)
            _log("[Sync] Ortak hafızanın adresi yeniden bulundu.")
            s = settings()
    if not (s.get("github_token") and s.get("gist_id")):
        _state["status"] = "kurulmadı"
        return "kurulmadı"
    alive = _state["thread"] is not None and _state["thread"].is_alive()
    if not alive and not _state["stop"].is_set():
        if start(_state["inject"]):
            _keeper["broken"] = 0
            return ""
        from core.neural_journal import JournalBusy, set_aside
        if isinstance(_state.get("start_error"), JournalBusy):
            return _state["status"]                          # the other one is closing: again in a moment
        _keeper["broken"] += 1
        if _keeper["broken"] < 3:
            return _state["status"]
        from memory.config_manager import CONFIG_DIR
        with _start_lock:
            aside = set_aside(CONFIG_DIR)
        _state["fresh_record"] = True                        # what was done already is not known any more: old commands are not run again
        _log(f"[Sync] Açılmayan cihaz kaydı kenara alındı: {aside}")
        return "" if start(_state["inject"]) else _state["status"]
    return "" if connected(now) else str(_state.get("status") or "")


def keep(inject, tell=None) -> None:
    """Connect, and stay so as long as FRIDAY runs. tell(text, ok): said once when the others cannot see this computer, and once when they can again."""
    _state["inject"] = inject
    _keeper["tell"] = tell
    if _keeper["thread"] and _keeper["thread"].is_alive():
        return
    _keeper.update(since=time.time(), told="", broken=0)
    _keeper["thread"] = threading.Thread(target=_keep_loop, daemon=True, name="friday-sync-keeper")
    _keeper["thread"].start()


def _report(why: str, now: float) -> None:
    tell = _keeper["tell"] or (lambda _t, _ok: None)
    if connected(now):
        if _keeper["told"]:
            _keeper["told"] = ""
            tell("Telefon bu bilgisayarı yeniden görüyor.", True)
        _keeper["since"] = now
    elif why and now - _keeper["since"] > SILENT_TOO_LONG and not _limited():
        words = _words(why)
        if words != _keeper["told"] and not (why == "kurulmadı" and not _was_connected()):
            _keeper["told"] = words
            tell(f"Telefon bu bilgisayarı göremiyor: {words}.", False)


def _was_connected() -> bool:
    """Somebody who never set it up is not told that it is missing."""
    try:
        from memory.config_manager import CONFIG_DIR
        return bool(settings().get("github_token")) or (Path(CONFIG_DIR) / "neural_sync.sqlite3").exists()
    except Exception as exc:
        _swallowed(exc)
        return False


def _keep_loop() -> None:
    while not _state["stop"].is_set():
        try:
            _report(mend(), time.time())
        except Exception as exc:
            _log(f"[Sync] bağlı tutma: {type(exc).__name__}: {exc}")
        _state["stop"].wait(KEEP_EVERY)


def reconnect(wait: float = 25.0) -> tuple[bool, str]:
    """'telefon laptopu görmüyor': looks now, puts right what it can, and says what is really so."""
    _state["last_beat"], _state["etag"], _state["poke"] = 0.0, "", True
    asked, end = time.time(), time.time() + wait
    why = ""
    while time.time() < end:
        why = mend()
        if float(_state.get("beat_ok") or 0) >= asked:
            return True, "Bağlı: telefon bu bilgisayarı şimdi görüyor."
        if why == "kurulmadı":
            break
        time.sleep(0.5)
    return False, f"Telefon bu bilgisayarı göremiyor: {_words(why or status())}."


def stop() -> None:
    _state["stop"].set()


def say_goodbye() -> None:
    """Closing or updating: tell the other devices at once that this computer no longer
    speaks, so the voice moves to another device now instead of when the heartbeat ages
    out (otherwise two devices answer for a while, or none does)."""
    if _state.get("goodbye_sent"):
        return
    _state["goodbye_sent"] = True
    try:
        s = settings()
        token, gid = s.get("github_token", ""), s.get("gist_id", "")
        if not token or not gid:
            return
        _presence_send(_presence_msg(bye=True), wait=True)
        me = device_id()
        info = {"id": me, "name": device_name(), "kind": "pc", "os": platform.system(),
                "seen": _now(), "commands": False, "active": False, "claim": ""}
        write_files(token, gid, {f"device-{me}.json": json.dumps(info, ensure_ascii=False)})
    except Exception as exc:
        _log(f"[Sync] goodbye: {exc}")


def _poll_delay() -> float:
    status = str(_state.get("status") or "").lower()
    until = float(_state.get("rate_reset") or 0) - time.time()
    if until > 0:
        return min(3600.0, until + 5.0)          # back exactly when the hourly allowance returns
    if "rate limit" in status or "403" in status or "429" in status:
        return RATE_LIMIT_PAUSE
    with _state["lock"]:
        busy = (bool(_state["turns"]) or bool(_state["rem_new"]) or bool(_state["out_cmds"])
                or bool(_state["img_new"]) or bool(_state["pending"]))
    if busy:
        _state["busy_at"] = time.time()
    return POLL_SECONDS if time.time() - float(_state.get("busy_at") or 0) < BUSY_WINDOW else IDLE_POLL_SECONDS


def _limited() -> bool:
    status = str(_state.get("status") or "").lower()
    return float(_state.get("rate_reset") or 0) > time.time() or "rate limit" in status or "403" in status or "429" in status


def _loop() -> None:
    _state["status"] = "bağlanıyor"
    _state["busy_at"] = time.time()
    next_cycle = 0.0
    while not _state["stop"].is_set():
        # presence keeps beating even when GitHub is slow or rate-limited
        if time.time() - float(_state.get("presence_beat") or 0) > PRESENCE_EVERY:
            _state["presence_beat"] = time.time()
            _apart("varlık", lambda: _presence_send(_presence_msg()))
        if time.time() >= next_cycle:
            try:
                _cycle()
            except Exception as exc:
                _state["status"] = f"hata: {exc}"[:120]
                _log(f"[Sync] {exc}")
            next_cycle = time.time() + _poll_delay()
        until = time.time() + max(0.5, min(next_cycle - time.time(), HEARTBEAT_EVERY / 2))
        while time.time() < until and not _state["stop"].wait(min(0.4, max(0.05, until - time.time()))):
            if _state.pop("poke", None) and not _limited():
                next_cycle, _state["busy_at"] = 0.0, time.time()
                break


def _cycle() -> None:
    with _cycle_lock:
        _cycle_locked()


def _cycle_locked() -> None:
    s = settings()
    token, gid = s.get("github_token", ""), s.get("gist_id", "")
    if not token or not gid:
        _state["status"] = "kurulmadı"
        return
    journal = _state.get("journal")
    if journal is None and _state.get("journal_required"):
        _state["status"] = "hata: cihaz kaydı açılamadı; eşitleme durduruldu"
        return
    if journal is not None and journal.scope != gid:
        _state["status"] = "hata: cihaz eşitleme hesabı değişti; bekleyen kayıtlar korunuyor"
        return
    me = device_id()
    now = time.time()
    writes: dict[str, str] = {}
    force = now - _state["last_memory"] > MEMORY_EVERY or now - _state["last_beat"] > HEARTBEAT_EVERY
    with _state["lock"]:
        has_turns = (bool(_state["turns"]) or bool(_state["rem_new"]) or bool(_state["out_cmds"])
                     or bool(_state["img_new"]))
        answered = [p for p in _state["pending"] if p.get("reply") is not None or now - p["at"] > REPLY_WAIT]
    files, tag, err = read_gist(token, gid, "" if (force or has_turns or answered) else _state["etag"])
    if err:
        _state["status"] = f"hata: {err}"[:120]
        return
    if files is None:                  # nothing changed, nothing to send
        _state["status"] = "bağlı"
        _update_owner(me)              # a device can still time out
        return
    _state["etag"] = tag
    _state["status"] = "bağlı"

    # 0. who speaks
    others = []
    for name, text in files.items():
        if name.startswith("device-") and name != f"device-{me}.json":
            try:
                d = json.loads(text)
                if isinstance(d, dict) and isinstance(d.get("id"), str) and d["id"]:
                    others.append(fit(d, _DEVICE))
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
    _state["devices"] = others
    _update_owner(me)
    _apart("cihazlar", _watch_devices, others, now)
    _apart("denetim", _collect_diags, files)

    # 0b. "update every device" — pressed on another device
    try:
        upd = json.loads(files.get("update.json") or "{}")
    except Exception:
        upd = {}
    if not isinstance(upd, dict):
        upd = {}                                     # one damaged file must not stop all the others
    ts = str(upd.get("ts") or "")
    if ts:
        seen = _state.get("update_seen")
        if seen is None:
            _state["update_seen"] = ts                # first look: remember, don't act
        elif ts > seen:
            _state["update_seen"] = ts
            cb = _state.get("on_update")
            if cb:
                _log(f"[Sync] {upd.get('by', 'Bir cihaz')} bütün cihazları güncelliyor.")
                try:
                    cb()
                except Exception as exc:
                    _log(f"[Sync] update: {exc}")

    # 1. commands addressed to this computer
    inbox_name = f"inbox-{me}.json"
    try:
        inbox = json.loads(files.get(inbox_name) or "[]")
        if inbox:
            _state["busy_at"] = time.time()
    except Exception:
        inbox = None
    if not isinstance(inbox, list) or any(not isinstance(cmd, dict) for cmd in inbox):
        _log("[Sync] Geçersiz gelen kutusu korunuyor.")
        inbox = []
    cmd_files = _cmd_files_for(files, me)
    if cmd_files:
        _state["busy_at"] = time.time()
    if _state.pop("fresh_record", None):             # a new record does not know what was done: waiting commands are answered, not run
        for cmd in [*inbox, *(c for _n, c in cmd_files)]:
            cid = str(cmd.get("id") or "")
            if cid and cid not in _state["done"]:
                _state["done"].add(cid)
                _reply(cid, "Bu komut FRIDAY'in kaydı yenilenmeden önce gelmişti; yapılıp yapılmadığı bilinmiyor, yeniden iste.")
    handled_files = [name for name, cmd in cmd_files if str(cmd.get("id")) in _state["done"]]
    for name, cmd in cmd_files:
        if str(cmd.get("id")) not in {str(c.get("id")) for c in inbox}:
            inbox.append(cmd)
    for cmd in inbox:
        cid = str(cmd.get("id") or "")
        if not cid or cid in _state["done"]:
            continue
        handled_files += [name for name, c in cmd_files if str(c.get("id")) == cid]
        with _state["lock"]:
            journal = _state.get("journal")
            placeholder = {"id": cid, "at": time.time(), "reply": None}
            already_waiting = any(p.get("id") == cid for p in _state["pending"])
            queues = {name: _state[name] for name in _DURABLE_QUEUES}
            if not already_waiting:
                queues["pending"] = [*_state["pending"], placeholder]
            is_new = journal.claim(me, cid, queues) if journal is not None else True
            if journal is not None and is_new and not already_waiting:
                _state["pending"].append(placeholder)
        if not is_new:
            _state["done"].add(cid)
            # The process may have stopped after recording the claim but
            # before reporting the result. Do not execute it a second time.
            with _state["lock"]:
                pending = any(p.get("id") == cid for p in _state["pending"])
            try:
                published = json.loads(files.get(f"outbox-{me}.json") or "[]")
                pending = pending or (isinstance(published, list) and
                                      any(isinstance(p, dict) and p.get("id") == cid for p in published))
            except (ValueError, TypeError):
                pending = True  # preserve malformed output, do not guess
            if not pending:
                _reply(cid, "Bu komut daha önce alındı; sonucu doğrulanamadı ve otomatik tekrarlanmadı.")
            continue
        _state["done"].add(cid)
        if cmd.get("kind") == "diag":            # another device's audit asks how this computer is
            writes[f"diag-{me}.json"] = json.dumps(_own_diag(str(cmd.get("nonce") or "")), ensure_ascii=False)
            with _state["lock"]:
                _state["pending"] = [p for p in _state["pending"] if p.get("id") != cid]
            continue
        if cmd.get('kind') == 'workspace':                 # from a device still on the old web app
            _reply(cid, json.dumps({'ok': False, 'error': 'workspace_removed',
                                    'message': 'FRIDAY çalışma alanı kaldırıldı.'}, ensure_ascii=False))
        elif cmd.get("kind") in ("line", "panel"):         # the phone's own screens (core/phone_line.py, core/phone_panel.py)
            threading.Thread(target=_phone_asks, args=(cid, cmd), daemon=True, name="sync-phone").start()
        elif cmd.get("kind") in _ITEM_KINDS:
            _receive_item(cid, cmd, str(cmd.get("from") or "cihaz"))
        else:
            _run_command(cid, str(cmd.get("text") or ""), str(cmd.get("from") or "cihaz"), **({"own": True} if cmd.get("own") is True else {}))
    # The old inbox file is never rewritten: another device may have added a command to it since it was read.
    # Its entries are not run twice (the device journal and `done` know every id). Only the cmd- files this
    # computer claimed are deleted — each by name, so nothing else in the gist is touched.
    for name in dict.fromkeys(handled_files):
        writes[name] = None

    # 2. answers — and, before the answer, proof that the command arrived. Only this computer writes its
    # outbox, so rewriting it is safe. States: calisiyor (claimed, running), bitti, basarisiz,
    # yanitsiz (claimed, no answer within REPLY_WAIT). A phone says "aldı" only when it sees one of these.
    with _state["lock"]:
        answered = [p for p in _state["pending"] if p.get("reply") is not None or now - p["at"] > REPLY_WAIT][:10]
        running = [p for p in _state["pending"] if p.get("reply") is None and now - p["at"] <= REPLY_WAIT]
    try:
        outbox = json.loads(files.get(f"outbox-{me}.json") or "[]")
    except Exception:
        outbox = None
    if isinstance(outbox, list) and all(isinstance(o, dict) for o in outbox):
        by_id = {str(o.get("id")): o for o in outbox if o.get("id")}
        changed = False
        for p in running:
            if str(p["id"]) not in by_id:
                entry = {"id": p["id"], "ts": _now(), "state": "calisiyor"}
                outbox.append(entry)
                by_id[str(p["id"])] = entry
                changed = True
        for p in answered:
            reply = p.get("reply")
            state = ("yanitsiz" if reply is None else
                     "basarisiz" if str(reply).startswith(("status=failed", "status=error")) else "bitti")
            final = {"id": p["id"], "ts": _now(), "state": state,
                     "reply": reply or "Komutu aldım ama henüz bir yanıt üretmedim."}
            old_entry = by_id.get(str(p["id"]))
            if old_entry is None:
                outbox.append(final)
            elif old_entry.get("state") in (None, "calisiyor") and "reply" not in old_entry:
                old_entry.clear()
                old_entry.update(final)
            else:
                continue
            by_id[str(p["id"])] = final
            changed = True
        if changed or answered:
            writes[f"outbox-{me}.json"] = json.dumps(outbox[-40:], ensure_ascii=False)
    else:
        answered = []  # preserve both the malformed remote data and local replies

    _state["names"] = set(files)
    # 3. recent conversation
    with _state["lock"]:
        turns = list(_state["turns"])
    try:
        recent = json.loads(files.get("recent.json") or "[]")
    except Exception:
        recent = None
    if not isinstance(recent, list) or any(not isinstance(t, dict) for t in recent):
        recent = []
        turns = []  # do not overwrite malformed remote history
    if turns:
        ids = {t.get("sync_id") for t in recent if t.get("sync_id")}
        for turn in turns:
            sid = turn.get("sync_id")
            if (sid and sid not in ids) or (not sid and turn not in recent):
                recent.append(turn)
                if sid:
                    ids.add(sid)
    kept = fresh_turns(recent, now)
    if turns or (recent and not kept):
        writes["recent.json"] = json.dumps(kept, ensure_ascii=False)
    recent = _state["recent"] = kept
    _apart("son konuşma", _watch_remote_turns, recent)

    # 3-. notifications: shared keys and who turned them on
    _apart("bildirim", _push_setup, files, writes)

    _apart("bildirim", _push_inboxes, files, now)

    # 3a. things this computer sends to the phone, tablet, TV …
    outgoing = _deliver_out(files, writes)

    # 3c. the picture gallery
    try:
        cloud_g = json.loads(files.get("images.json") or "[]")
    except Exception:
        cloud_g = None
    with _state["lock"]:
        new_g = list(_state["img_new"])
    if not isinstance(cloud_g, list) or any(not isinstance(g, dict) for g in cloud_g):
        cloud_g = []
        new_g = []
    merged_g = merge_gallery(cloud_g if isinstance(cloud_g, list) else [], new_g)
    _state["gallery"] = merged_g
    if new_g:
        writes["images.json"] = json.dumps(merged_g, ensure_ascii=False)

    # 3b. reminders, shared by every device
    reminders = _apart("hatırlatıcı", _sync_reminders, files, writes, now, default=[])

    # 4. memory, both ways
    if now - _state["last_memory"] > MEMORY_EVERY:
        _state["last_memory"] = now
        try:
            cloud = json.loads(files.get("memory.json") or "{}")
        except ValueError:
            cloud = None
            _log("[Sync] Geçersiz uzak hafıza korunuyor.")
        if isinstance(cloud, dict):
            merged = _apart("hafıza", _merge_local_memory, cloud)
            if merged is not None and merged != cloud:
                writes["memory.json"] = json.dumps(merged, ensure_ascii=False)

    # 4b. this computer's projects, so the phone can tell how they are going
    if _state.get("last_projects", 0.0) + MEMORY_EVERY < now:
        _state["last_projects"] = now
        summary = json.dumps({"computer": device_name(), "projects": _apart("projeler", projects_summary, default=[])}, ensure_ascii=False)
        if summary != (files.get(f"projects-{me}.json") or ""):
            writes[f"projects-{me}.json"] = summary

    # 4c. a device's battery is running out: the voice says so, once
    _apart("pil", _battery_watch, me)

    # 5. heartbeat
    if now - _state["last_beat"] > HEARTBEAT_EVERY:
        _state["last_beat"] = now
        info = {"id": me, "name": device_name(), "kind": "pc", "os": platform.system(),
                "seen": _now(), "commands": True, "active": _state["active"],
                "claim": _state["claim"], "caps": _apart("yetenekler", capabilities, default=[]), "ver": _apart("sürüm", app_version, default=""), **health()}
        writes[f"device-{me}.json"] = json.dumps(info, ensure_ascii=False)

    beat = writes.get(f"device-{me}.json")
    sent = not writes or write_files(token, gid, writes)
    refused = _state.get("write_said") or "yanıt yok"
    if beat and (sent or (len(writes) > 1 and write_files(token, gid, {f"device-{me}.json": beat}))):
        _state["beat_ok"] = now                       # one file GitHub refuses must not make this computer look switched off
    if sent:
        with _state["lock"]:
            batches = {"pending": answered, "turns": turns, "out_cmds": outgoing,
                       "img_new": new_g, "rem_new": reminders}
            replacements = {}
            for name, batch in batches.items():
                ids = {id(item) for item in batch}
                replacements[name] = [item for item in _state[name] if id(item) not in ids]
            if any(batches.values()):
                _save_queues_locked(replacements)
                _state.update(replacements)
        _state["etag"] = ""
    else:
        # Force a fresh snapshot after a failed or ambiguous write. Queues stay
        # intact; identifiers prevent a retry from appending the same item.
        _state["etag"] = ""
        _state["status"] = f"hata: eşitleme yazılamadı ({refused}); yeniden denenecek"
        _state["last_memory"] = _state["last_beat"] = 0.0
        _state["last_projects"] = 0.0


def _update_owner(me: str) -> None:
    devs = _with_presence([d for d in _state["devices"] if d.get("id") != me]) + [{"id": me, "name": device_name(), "kind": "pc",
                                       "active": _state["active"], "seen": _now(),
                                       "claim": _state["claim"]}]
    owner = voice_owner(devs)
    if owner == _state["owner"]:
        return
    _state["owner"] = owner
    cb = _state["on_owner"]
    if cb:
        name = next((d.get("name", "") for d in devs if d.get("id") == owner), "")
        try:
            cb(owner in (None, me), name)
        except Exception as exc:
            _log(f"[Sync] owner callback: {exc}")


# ── things sent to this computer (a picture, code, a link) ───────────────────
_ITEM_KINDS = ("image", "code", "text", "open", "screenshot", "say")


def on_item(fn) -> None:
    """fn(kind, path_or_url, title, text) — show what another device sent."""
    _state["on_item"] = fn


def _reply(cid: str, text: str) -> None:
    with _state["lock"]:
        _reply_locked(cid, text)


def _received_dir() -> Path:
    from core.identity import works_home
    d = works_home() / "Gelenler"
    try:
        d.mkdir(parents=True, exist_ok=True)
        return d
    except OSError:
        d = Path(__file__).resolve().parent.parent / "received"
        d.mkdir(parents=True, exist_ok=True)
        return d


def _safe_name(name: str, default: str) -> str:
    import re
    n = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", str(name or "")).strip(" ._")
    return (n or default)[:80]


def _show(kind: str, target: str, title: str, text: str = "") -> None:
    cb = _state.get("on_item")
    if cb:
        try:
            cb(kind, target, title, text)
        except Exception as exc:
            _log(f"[Sync] show: {exc}")


def _open_link(cid: str, url: str, title: str) -> None:
    from core import open_page
    if not open_page.page(url):
        return _reply(cid, "Bilgisayarda tarayıcı açılamadı.")
    _show("open", url, title or url)
    _reply(cid, f"Bilgisayarda açıldı: {title or url}")


def _receive_item(cid: str, cmd: dict, sender: str) -> None:
    kind, title = cmd.get("kind"), str(cmd.get("title") or "")
    try:
        if kind == "open":
            url = str(cmd.get("url") or "")
            if not url.lower().startswith(("http://", "https://")):
                return _reply(cid, "Geçerli bir adres değil.")
            threading.Thread(target=_open_link, args=(cid, url, title), daemon=True, name="sync-open").start()
            return
        if kind == "say":                                      # said aloud here; never an order: a phone sends its messages back this way
            body = str(cmd.get("text") or "").strip()[:4000]
            if body:
                _show("say", sender, title or f"{sender} cihazından", body)
            return _reply(cid, "Bilgisayarda söylenecek." if body else "Söylenecek söz yok.")
        if kind in ("code", "text"):
            body = str(cmd.get("text") or "")
            name = _safe_name(cmd.get("filename") or title, "kod.txt" if kind == "code" else "not.txt")
            path = _received_dir() / name
            if path.exists():
                path = path.with_name(f"{path.stem}_{time.strftime('%H%M%S')}{path.suffix}")
            path.write_text(body, encoding="utf-8")
            _show(kind, str(path), f"{sender}: {name}", body)
            return _reply(cid, f"Bilgisayara kaydedildi ve ekranda: {path}")
        if kind == "screenshot":
            threading.Thread(target=_send_screenshot, args=(cid, cmd), daemon=True, name="sync-shot").start()
            return
        if kind == "image":
            threading.Thread(target=_receive_image, args=(cid, cmd, sender), daemon=True,
                             name="sync-image").start()
            return
    except Exception as exc:
        _reply(cid, f"Bilgisayar alamadı: {exc}")


def _queue_to(dev_id: str, cmd: dict) -> None:
    item = dict(cmd)
    item.update({"id": f"{device_id()}-{uuid.uuid4().hex}", "from": device_name(), "ts": _now()})
    with _state["lock"]:
        _enqueue_locked("out_cmds", (dev_id, item))


def deliver_to_voice(title: str, text: str) -> str:
    """When another device has the voice (the user is on the phone), send a
    finished result there: it shows it and says the headline. Returns the
    device name, or "" when this computer has the voice or nothing is linked."""
    owner = _state.get("owner")
    if not owner or owner == device_id() or not settings().get("gist_id"):
        return ""
    dev = next((d for d in devices() if d.get("id") == owner), None)
    if not dev or dev.get("kind") == "pc":
        return ""
    _queue_to(owner, {"kind": "report", "title": str(title)[:200], "text": str(text)[:20000]})
    return str(dev.get("name") or "")


def _phone_asks(cid: str, cmd: dict) -> None:
    """An offer for the direct line, or — where that cannot be had — one question of the phone's own screens. The answer is JSON."""
    try:
        if cmd["kind"] == "line":
            from core import phone_line
            try:
                said = {"ok": True, "answer": phone_line.accept(cid, cmd.get("offer"))}
            except phone_line.LineError as exc:
                said = {"ok": False, "why": str(exc)}
        else:
            from core import phone_panel
            args = cmd.get("args") if isinstance(cmd.get("args"), dict) else {}
            said, picture = phone_panel.by_mail(str(cmd.get("op") or ""), args, cmd.get("own") is True)
            if picture and cmd.get("reply_to"):
                _queue_to(str(cmd["reply_to"]), {"kind": "panel", "of": cid, **picture})
        _reply(cid, json.dumps(said, ensure_ascii=False))
    except Exception as exc:                         # noqa: BLE001 - without an answer the phone waits for nothing
        _reply(cid, json.dumps({"ok": False, "why": f"Bilgisayarda olmadı: {exc}"[:300]}, ensure_ascii=False))
    _state["poke"] = True                            # out with it now


def _send_screenshot(cid: str, cmd: dict) -> None:
    """The phone asked to see this computer's screen: a picture of it goes
    back to that device, which shows it and lets its brain look at it."""
    import base64
    try:
        from core import remote_control
        data = remote_control.screenshot_jpeg(1400, 65)
        target = str(cmd.get("reply_to") or "")
        if not data:
            return _reply(cid, "Ekran görüntüsü alınamadı.")
        if not target:
            return _reply(cid, "Görüntüyü kime göndereceğimi bilmiyorum.")
        _queue_to(target, {"kind": "image", "data": base64.b64encode(data).decode(), "mime": "image/jpeg",
                           "title": f"{device_name()} ekranı, {time.strftime('%H:%M')}", "see": True,
                           "question": str(cmd.get("question") or "")})
        _reply(cid, "Ekran görüntüsü gönderildi; birkaç saniyede gelir.")
    except Exception as exc:
        _reply(cid, f"Ekran görüntüsü gönderilemedi: {exc}")


def _receive_image(cid: str, cmd: dict, sender: str) -> None:
    import base64
    try:
        from core import image_studio
        data, mime = b"", str(cmd.get("mime") or "image/png")
        if cmd.get("data"):
            data = base64.b64decode(cmd["data"])
        elif str(cmd.get("url") or "").startswith("https://"):
            req = urllib.request.Request(cmd["url"], headers={"User-Agent": "FRIDAY/1.0"})
            with urllib.request.urlopen(req, timeout=150) as r:
                mime = (r.headers.get("Content-Type") or mime).split(";")[0]
                data = r.read()
        if len(data) < 100:
            return _reply(cid, "Resim bilgisayara gelmedi.")
        ext = {"image/jpeg": ".jpg", "image/webp": ".webp"}.get(mime, ".png")
        prompt = str(cmd.get("prompt") or cmd.get("title") or "")
        path = image_studio.out_dir() / f"{time.strftime('%Y%m%d-%H%M%S')}_{_safe_name(sender, 'cihaz')}{ext}"
        path.write_bytes(data)
        # remembered like one drawn here, so "değiştir" works on it too
        image_studio._remember(path, prompt or f"{sender} gönderdi", en=cmd.get("en") or "",
                               seed=cmd.get("seed") or None, url=cmd.get("url") or "",
                               engine="free" if cmd.get("url") else "received")
        _show("image", str(path), f"{sender} gönderdi" + (f": {prompt[:60]}" if prompt else ""))
        _reply(cid, f"Resim bilgisayara kaydedildi ve ekranda: {path}")
    except Exception as exc:
        _reply(cid, f"Resim bilgisayara kaydedilemedi: {exc}")


def _run_command(cid: str, text: str, sender: str, own: bool = False) -> None:
    text = text.strip()
    if not text:
        return
    if text.startswith("update:"):
        cb = _state.get("on_update")
        reply = "Güncelleme başladı; FRIDAY kendini yeniden açacak." if cb else "Güncelleme burada başlatılamıyor."
        with _state["lock"]:
            _reply_locked(cid, reply)
        if cb:
            try:
                cb()
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
        return
    if text.startswith("adb:"):
        # the phone's projector/TV remote: "adb:key:up", "adb:app:youtube", "adb:type:…", "adb:url:…"
        def go():
            try:
                from core import adb_control as A
                _, kind, arg = (text.split(":", 2) + ["", ""])[:3]
                _ok, msg = A.order(kind, arg)          # on the projector or TV used last
            except Exception as exc:
                msg = f"Kumanda: {exc}"
            with _state["lock"]:
                _reply_locked(cid, msg)
        threading.Thread(target=go, daemon=True, name="sync-adb").start()
        return
    if text.startswith("quick:"):
        from core import remote_control
        ok, msg, extra = remote_control.perform(text.split(":", 1)[1].strip())
        with _state["lock"]:
            _reply_locked(cid, msg if not extra.get("image") else msg + " (görüntü bilgisayarda)")
        return
    inject = _state["inject"]
    with _state["lock"]:
        _ensure_pending_locked(cid)
    if inject is None:
        with _state["lock"]:
            _set_reply_locked(cid, "Bu bilgisayarda sesli oturum açık değil.")
        return
    try:
        from core import provenance
        provenance.user_said(text)              # said on the phone is said by the owner (the phone asks when a page wanted it)
        if own:
            from core import full_authority
            full_authority.phone_said()         # his words are the yes: nobody sits here to press one
        inject(f"[{sender} cihazından komut] {text}")
    except Exception as exc:
        with _state["lock"]:
            _set_reply_locked(cid, f"Komut iletilemedi: {exc}")


# ── the setup link for other devices ─────────────────────────────────────────

# The page stands under the repository's name. When the repository is renamed GitHub leads git and downloads on to the new name,
# but not the page: the old address is simply gone (25.12.2026, JARV-S → FRIDAY). So the name that answers is the one that is used.
WEB_HOST = "https://fatmakahraman304-hash.github.io/"
WEB_NAMES = ("FRIDAY", "JARV-S")
WEB_URL = f"{WEB_HOST}{WEB_NAMES[0]}/"
_web = {"url": "", "at": 0.0}


def web_version(url: str, timeout: float = 6.0) -> str:
    """The version of the page at this address; raises when there is none."""
    with urllib.request.urlopen(f"{url}version.json?t={int(time.time())}", timeout=timeout) as r:
        return str(json.loads(r.read().decode()).get("version", ""))


def web_url() -> str:
    """The address the page answers at now (asked again every ten minutes); without internet the last one that did."""
    if _testing.running_tests():
        return WEB_URL
    if _web["url"] and time.time() - _web["at"] < 600:
        return _web["url"]
    for name in WEB_NAMES:
        try:
            if web_version(f"{WEB_HOST}{name}/"):
                _web.update(url=f"{WEB_HOST}{name}/", at=time.time())
                return _web["url"]
        except (OSError, ValueError) as exc:
            _swallowed(exc)
    return _web["url"] or WEB_URL


def github_login(token: str = "") -> str:
    """The GitHub account name the token belongs to (cached in the settings). The phone shows it before
    it connects, so a stranger's link cannot quietly tie a device to someone else's memory."""
    s = settings()
    token = token or s.get("github_token", "")
    if not token:
        return ""
    if s.get("github_login") and s.get("github_login_for") == token[-6:]:
        return str(s["github_login"])
    status, data, _ = _req("GET", "/user", token, timeout=8.0)
    login = str((data or {}).get("login") or "") if status == 200 else ""
    if login:
        save_settings(github_login=login, github_login_for=token[-6:])
    return login


def setup_code(gemini_key: str, device: str = "") -> str:
    """What ties another device of the owner's to the shared memory; "" while there is none."""
    import base64
    s = settings()
    if not gemini_key and not (s.get("github_token") and s.get("gist_id")):
        return ""
    payload = {"g": gemini_key or "", "t": s.get("github_token", ""), "i": s.get("gist_id", ""),
               "n": _assistant_name(), "u": github_login(), "v": 2}
    if device:
        payload["d"] = device
    if s.get("memory_secret"):
        payload["m"] = s["memory_secret"]          # the only way the key travels (after '#': never sent to a server)
    return base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode().rstrip("=")


def setup_link(gemini_key: str) -> str:
    """The link that sets up the web FRIDAY on another device. The device decodes it, shows which GitHub
    account it would join, and saves nothing until the owner confirms (web/setup_link.js)."""
    return f"{web_url()}#s={setup_code(gemini_key)}"


def _assistant_name() -> str:
    try:
        from memory.config_manager import get_assistant_name
        return get_assistant_name() or "FRIDAY"
    except Exception:
        return "FRIDAY"
