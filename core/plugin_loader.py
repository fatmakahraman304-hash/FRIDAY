"""The plugins: the ones in plugins/ and the user's own. Found, checked and called like the tools in actions/ (core/action_loader.py), with three things more: a
plugin can be switched off, it may have settings of its own (`PLUGIN_SETTINGS`), and the user's own ones run only in the sandbox, once approved and unchanged.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Callable

from core import one_load
from core.action_loader import NO_PARAMETERS, Registry, Tool, chosen, read, read_folder, tell
from core.swallowed import note as _swallowed
from memory.config_manager import get_plugin_config, get_plugin_enabled

_HOME = Path(__file__).resolve().parent.parent
_OURS = frozenset(("core", "memory", "actions", "plugins", "config", "gui"))
_REMOVED = ("chat_draft.py",)                    # plugins of earlier versions that an old installation may still have


class PluginRegistry(Registry):
    WORD = "Plugin"

    def __init__(self, plugins: dict[str, Tool], logger: Callable[[str], None], notify: Callable[[str], None] | None = None, records: list[Tool] | None = None):
        super().__init__(plugins, logger, records)
        self._notify = notify or (lambda _line: None)          # what the user should read; the logger is for the console

    @staticmethod
    def _approved(tool: Tool) -> bool:
        """The user's own plugin is the very file he approved, byte for byte. One that was switched on since the start waits for the next one."""
        if tool.user_root is None:
            return True
        try:
            from core.user_plugin_approval import approved_source
            return tool.run is not None and hashlib.sha256(approved_source(tool.user_root, tool.name)).hexdigest() == tool.user_digest
        except Exception as exc:                 # noqa: BLE001 - what cannot be checked is not approved
            _swallowed(exc)
            return False

    def refusal(self, name: str) -> str:
        if why := super().refusal(name):
            return why
        if not get_plugin_enabled(name):
            return f"The '{name}' plugin is currently disabled."
        return "" if self._approved(self._tools[name]) else "Kullanıcı eklentisi onaylanmamış, değişmiş veya yeniden başlatma bekliyor."

    def broke(self, name: str, exc: Exception) -> None:
        super().broke(name, exc)
        self._notify(f"Plugin '{name}' failed — see the console for details.")

    def settings_schemas(self) -> list[dict]:
        """The settings page's sections, with what is saved now. Plugins that share a namespace share one section."""
        sections: dict[str, dict] = {}
        for name, tool in self._tools.items():
            if tool.settings and not self.refusal(name):
                space = tool.settings.get("namespace") or name
                sections.setdefault(space, {"plugin": name, "namespace": space, "title": tool.settings.get("title") or name, "fields": tool.settings["fields"],
                                            "values": get_plugin_config(space), "action": tool.settings.get("action")})
        return list(sections.values())

    def list_for_ui(self) -> list[dict]:
        """Every plugin file, also the ones that cannot be used, for the plugins page."""
        return [{"name": tool.name, "description": tool.description, "file": tool.file, "valid": tool.valid, "error": tool.error,
                 "enabled": tool.valid and get_plugin_enabled(tool.name), "external": tool.user_root is not None, "loaded": tool.valid and self._approved(tool)}
                for tool in self._all_records]


# ── why a file could not be loaded, for whoever put it there ─────────────────
def _load_error(path: Path, exc: Exception) -> str:
    missing = (getattr(exc, "name", None) or "").split(".") if isinstance(exc, ModuleNotFoundError) else [""]
    if len(missing) == 2 and missing[0] == "plugins" and missing[1].startswith("_"):
        return f"it needs the file '{missing[1]}.py', which belongs to it: put that beside {path.name} and start again"
    top = missing[0]
    if not top:
        return f"it could not be loaded: {exc}"
    if top in _OURS or (_HOME / top).is_dir() or (_HOME / f"{top}.py").is_file():          # never "pip install core": a stranger's package may have that name
        return f"it needs '{'/'.join(missing)}.py', a part of a newer FRIDAY: update the app, there is nothing to install"
    return f"it needs a package that is not installed: pip install {top}"


def _send_strays_away(folder: Path, logger, notify) -> None:
    """A file in FRIDAY's own folder that she did not come with is never run there: it goes to the user's own plugins, where it waits for approval."""
    from core import shipped_code
    if shipped_code.shipped(folder) is None:
        return
    for stray in shipped_code.strays(folder):
        try:
            from core.sandbox import learned
            moved = learned.migrate_stray(stray)
        except Exception as exc:                 # noqa: BLE001
            logger(f"Plugin not shipped with FRIDAY: {stray.name} — not loaded ({type(exc).__name__})")
            continue
        logger(f"Plugin not shipped with FRIDAY: {stray.name} — moved to the user store as '{moved}', waiting for approval (runs only in the sandbox)")
        notify(f"'{stray.stem}' aracı FRIDAY'in içinden çıkarıldı; onaylarsan yalnız sandbox'ta çalışır.")


def _read(path: Path) -> Tool:
    module = one_load.load(f"plugins.{path.stem}", path)       # the running copy: its locks and job state are the real ones
    tool, settings = read(getattr(module, "PLUGIN", None), getattr(module, "run", None), path.name, "PLUGIN"), getattr(module, "PLUGIN_SETTINGS", None)
    if isinstance(settings, dict) and isinstance(settings.get("fields"), list):
        tool.settings = settings
    return tool


def discover_plugins(plugins_dir: Path, core_tool_names: set[str], logger: Callable[[str], None] = print, notify: Callable[[str], None] | None = None,
                     user_plugins_dir: Path | None = None) -> PluginRegistry:
    """The registry of a folder's plugins. FRIDAY's own folder brings the user's own ones with it; another folder does only when it is told where they are."""
    from core import boot_watch
    notify = notify or (lambda _line: None)
    if plugins_dir.resolve() == _HOME / "plugins":
        _send_strays_away(plugins_dir, logger, notify)
        if user_plugins_dir is None:
            from core.user_plugin_approval import directory
            user_plugins_dir = directory()
    records = read_folder(plugins_dir, _read, core_tool_names, _load_error, skip=_REMOVED)
    tell(records, PluginRegistry.WORD, logger)
    tools = {tool.name: tool for tool in records if tool.valid}
    if user_plugins_dir is not None and not boot_watch.SAFE:
        _discover_user_plugins(user_plugins_dir, core_tool_names, tools, records, logger)
    registry = PluginRegistry(tools, logger, notify, records)
    if user_plugins_dir is not None:
        _open_to_sandbox(registry)
    bad = len(records) - len(tools)
    logger(f"Plugin discovery complete: {len(tools)} active, {bad} rejected, {len(records)} total.")
    if bad:                                      # what works is no news; what does not is one line, the reasons are in the console
        notify(f"{bad} plugin(s) could not be loaded — see the console.")
    return registry


def _open_to_sandbox(registry: PluginRegistry) -> None:
    """The tools a sandboxed plugin was allowed to use go through this same registry and its checks."""
    def tool_runner(name, parameters):
        if getattr(registry._tools.get(name), "user_root", None) is not None:
            return "Bir kullanıcı eklentisi başka bir kullanıcı eklentisini çağıramaz."
        return registry.run(name, parameters)
    try:
        from core.sandbox import manager
        manager.configure(tool_runner=tool_runner)
    except Exception as exc:                     # noqa: BLE001
        _swallowed(exc)


def _discover_user_plugins(root, core_names, valid, records, logger):
    """Register approved, enabled user plugins — WITHOUT running a line of them in FRIDAY.

    The declaration is read from the source as a literal; run() becomes a call into the
    operating-system sandbox (core/sandbox). A plugin approved before the sandbox existed, one
    whose bytes or permissions changed, or one in quarantine stays listed with the reason and
    is not offered to the model. If this computer cannot isolate plugins, none of them runs."""
    from core.user_plugin_approval import approved_source, declaration, installed_names
    from core.sandbox import host, manager
    if root.is_symlink() or not root.is_dir():
        return
    reserved = {n.casefold() for n in core_names | set(valid)}
    isolated, how = host.isolation()
    try:
        names = installed_names(root)
    except ValueError:
        return
    for name in names:
        path = root / f"{name}.py"
        rec = Tool(name=name, file=path.name, user_root=root)
        try:
            if name.casefold() in reserved:
                raise ValueError("Yerleşik araç veya eklenti adıyla çakışıyor.")
            raw = approved_source(root, name)
            if not isolated:
                raise ValueError(f"Bu bilgisayarda eklenti yalıtımı yok ({how}); güvenlik için başlatılmadı.")
            meta = declaration(raw)
            parameters = meta.get("parameters", NO_PARAMETERS)
            if not isinstance(parameters, dict) or parameters.get("type") != "OBJECT":
                raise ValueError("PLUGIN['parameters'] geçersiz.")

            def sandboxed_run(parameters, player=None, _name=name):
                return manager.run(_name, parameters, player)
            rec = Tool(name=name, description=str(meta.get("description", "")).strip(),
                               parameters=parameters, run=sandboxed_run, file=path.name, valid=True,
                               **chosen(meta),
                               user_root=root, user_digest=hashlib.sha256(raw).hexdigest())
            if not get_plugin_enabled(name):
                rec.description = "Kullanıcı eklentisi kapalı."
            valid[name] = rec
            reserved.add(name.casefold())
        except Exception as exc:
            reason = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
            rec = Tool(name=name, file=path.name, user_root=root,
                               error=f"Kullanıcı eklentisi yüklenmedi: {reason[:200]}")
        records.append(rec)
        logger(f"User plugin: {path.name} — {'registered (sandboxed)' if rec.valid else 'not loaded: ' + rec.error}")
