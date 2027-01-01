"""A GitHub that keeps one gist in memory, for what core/sync_hub.py does with it."""
from __future__ import annotations

import contextlib
import json
import threading
import time
from unittest.mock import patch

from core import sync_hub as hub


@contextlib.contextmanager
def shared(tmp, files=None, said=None, saved=None):
    """→ the gist's files as they are on "GitHub". said: {"refuse": name} refuses a write with that file, {"status": 401} every call."""
    from memory import config_manager
    gist = {"memory.json": "{}", "recent.json": "[]", **(files or {})}
    said = {} if said is None else said
    saved = {"github_token": "t", "gist_id": "g"} if saved is None else saved

    def req(method, path, _token, body=None, etag="", timeout=0):
        if said.get("status"):
            return said["status"], {"message": "Bad credentials"}, ""
        if path.startswith("/gists?"):
            return 200, [{"id": "g", "description": "FRIDAY — ortak hafıza (gizli, silme)", "files": dict.fromkeys(gist, {})}, {"id": "x", "description": "not", "files": {}}], ""
        if method == "PATCH":
            if said.get("refuse") in body["files"]:
                return 422, {"message": "Validation Failed"}, ""
            for name, f in body["files"].items():
                gist.pop(name, None) if f is None else gist.__setitem__(name, f["content"])
        return 200, {"files": {n: {"content": t} for n, t in gist.items()}}, "e"
    state = {**{n: [] for n in hub._DURABLE_QUEUES}, "journal": None, "journal_required": False, "thread": None, "stop": threading.Event(), "done": set(), "etag": "",
             "last_memory": 0.0, "last_beat": 0.0, "last_projects": 0.0, "beat_ok": 0.0, "inject": None, "devices": [], "owner": None, "status": "kapalı", "rate_reset": 0,
             "goodbye_sent": True, "known_devices": {}, "start_error": None, "presence_beat": time.time() + 9e6}
    with patch.dict(hub._state, state), patch.dict(hub._keeper, {"thread": None, "since": 0.0, "broken": 0, "told": "", "tell": None}), \
            patch.object(hub, "settings", lambda: dict(saved)), patch.object(hub, "save_settings", lambda **v: saved.update(v)), patch.object(hub, "_req", req), \
            patch.object(hub, "device_id", lambda: "pc1"), patch.object(hub, "device_name", lambda: "Xalo"), patch.object(config_manager, "CONFIG_DIR", tmp), \
            patch.object(hub, "_presence_loop", lambda: None), patch.object(hub, "_presence_send", lambda *_a, **_k: None), patch.object(hub, "_merge_local_memory", lambda c: c), \
            patch.object(hub, "_battery_watch", lambda _m: None), patch.object(hub, "_push_setup", lambda *_a: None), patch.object(hub, "capabilities", lambda: ["screen"]), \
            patch.object(hub, "_sync_reminders", lambda *_a: []), patch.object(hub, "say_goodbye", lambda: None), patch.object(hub, "KEEP_EVERY", 0.05):
        try:
            yield gist
        finally:
            hub._state["stop"].set()
            for t in (hub._keeper["thread"], hub._state["thread"]):
                if t is not None:
                    t.join(5)
            if hub._state["journal"] is not None:
                hub._state["journal"].close()


def seen(gist) -> dict:
    """What the phone reads about this computer."""
    return json.loads(gist.get("device-pc1.json") or "{}")


def until(fit, seconds=8.0) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if fit():
            return True
        time.sleep(0.02)
    return False
