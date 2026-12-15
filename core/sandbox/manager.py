"""The life of a user plugin: install → inspect → approve → start / stop / restart → revoke →
uninstall. Every step is here, so the window, the voice tool and the tests use one path.

  install    copy a .py into the user plugin store, unapproved (nothing runs)
  inspect    read it without running it: name, SHA-256, what it asks for, risky code patterns,
             whether this computer can isolate it
  approve    the user's yes to THOSE bytes and THOSE permissions (any change → approve again)
  start      a sandboxed worker (also started on the first call)
  stop       end the worker; restart = stop + start
  revoke     withdraw approval; a running worker is stopped at once
  uninstall  revoke, stop, delete the file (and on Windows its AppContainer profile)

A plugin that breaks the protocol or a hard limit is quarantined by the host: it stops, a note
says why, and it does not run again until the user inspects and approves it again.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import shutil
import threading
from pathlib import Path

from core import user_plugin_approval as store
from core.sandbox import host, permissions as P

_pool: dict[str, host.SandboxedPlugin] = {}
_lock = threading.Lock()
_tool_runner = None
_show = None


def configure(tool_runner=None, show=None) -> None:
    """Where brokered tool calls and on-screen text go (set once by the plugin registry / UI)."""
    global _tool_runner, _show
    if tool_runner is not None:
        _tool_runner = tool_runner
    if show is not None:
        _show = show


def root() -> Path:
    return store.directory()


def install(path) -> str:
    """Copy a plugin file into the store, unapproved. Returns its name."""
    raw = store.read_source(Path(path))
    name, _digest = store.inspect_bytes(raw)
    r = root()
    r.mkdir(parents=True, exist_ok=True)
    stop(name)
    store.revoke(r, name)                          # a new file never inherits an old approval
    store._atomic_write(r / f"{name}.py", raw)
    host.audit(name, "installed")
    return name


def inspect(name_or_raw) -> dict:
    raw = name_or_raw if isinstance(name_or_raw, bytes) else store.read_source(root() / f"{name_or_raw}.py")
    name, digest = store.inspect_bytes(raw)
    report = {"name": name, "sha256": digest, "permissions": None, "lines": [], "problem": "",
              "flags": [], "isolation": host.isolation(), "legacy": False}
    meta = store.declaration(raw)
    report["legacy"] = "permissions" not in meta
    try:
        perms = P.parse(meta)
        report["permissions"] = perms
        report["lines"] = P.describe(perms)
    except P.PermissionError_ as exc:
        report["problem"] = str(exc)
    try:
        from plugins.plugin_review import inspect_source
        found = inspect_source(raw)
        report["flags"] = list(found.get("flags") or found.get("risks") or [])
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    if report["legacy"]:
        report["lines"].insert(0, "Eski biçim: izin beyanı yok; yalnız hesap yapabilir (dosya, ağ, araç kapalı).")
    return report


def approve(name: str, reviewed_digest: str, reserved: set[str] | None = None) -> str:
    raw = store.read_source(root() / f"{name}.py")
    stop(name)
    done = store.approve(root(), raw, reviewed_digest, reserved or set())
    host.audit(done, "approved", sha256=reviewed_digest)
    return done


def _plugin(name: str) -> host.SandboxedPlugin:
    raw = store.approved_source(root(), name)       # refuses: not approved, changed, legacy, quarantined
    perms = store.receipt(root(), name)["permissions"]
    with _lock:
        sp = _pool.get(name)
        if sp is None or sp.source != raw.decode("utf-8-sig") or sp.perms != perms:
            if sp is not None:
                sp.stop()
            sp = host.SandboxedPlugin(name, raw.decode("utf-8-sig"), perms, _tool_runner, _show)
            _pool[name] = sp
        return sp


def start(name: str) -> str:
    sp = _plugin(name)
    if not sp.alive():
        sp.start()
    return "çalışıyor"


def stop(name: str) -> None:
    with _lock:
        sp = _pool.pop(name, None)
    if sp is not None:
        sp.stop()


def restart(name: str) -> str:
    stop(name)
    return start(name)


def revoke(name: str) -> None:
    stop(name)
    store.revoke(root(), name)
    host.audit(name, "revoked")


def uninstall(name: str) -> None:
    stop(name)
    store.remove(root(), name)
    import os
    if os.name == "nt":
        from core.sandbox import windows
        windows.delete_container("FRIDAY.Plugin." + name)
    host.audit(name, "uninstalled")


def stop_all() -> None:
    for name in list(_pool):
        stop(name)


def run(name: str, parameters: dict, player=None) -> str:
    """The plugin registry's run() for a user plugin. Always text, never an exception."""
    if player is not None and _show is None and callable(getattr(player, "show_content", None)):
        configure(show=player.show_content)
    try:
        sp = _plugin(name)
    except ValueError as exc:
        stop(name)
        return f"Kullanıcı eklentisi çalıştırılmadı: {exc}"
    try:
        text = sp.invoke(dict(parameters or {}))
    except host.SandboxUnavailable as exc:
        return f"Bu bilgisayarda eklenti yalıtımı kurulamadı ({exc}); eklenti güvenlik için başlatılmadı."
    except Exception as exc:
        stop(name)
        return f"Eklenti başlatılamadı: {str(exc)[:200]}"
    from core import outcome
    return outcome.untrusted(f"plugin:{name}", text)


import atexit as _atexit
_atexit.register(stop_all)
