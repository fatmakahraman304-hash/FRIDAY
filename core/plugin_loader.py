"""
Plugin discovery, validation, collision detection, and dispatch.

Discovery runs once (FridayLive.__init__ calls discover_plugins()); the resulting
PluginRegistry is cached for the process lifetime. Enable/disable state is re-read
from config on every call to get_tool_declarations() / run() / list_for_ui(), so
toggling a plugin does not require restarting the app or re-importing anything.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

from core import outcome

import importlib.util
import hashlib
import types
import inspect
import re
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from memory.config_manager import get_plugin_enabled, get_plugin_config

_NAME_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,63}$")
_DEFAULT_PARAMS = {"type": "OBJECT", "properties": {}}

# Optional, and the same contract actions use: a plugin that takes a moment can
# say so, and the model carries on talking instead of waiting on it. See
# core/action_loader.py for what each value means.
_BEHAVIORS = ("BLOCKING", "NON_BLOCKING")
_SCHEDULING = ("WHEN_IDLE", "SILENT", "INTERRUPT")


def _opt_upper(value, allowed: tuple[str, ...]) -> Optional[str]:
    v = str(value or "").strip().upper()
    return v if v in allowed else None

def _opt_tier(value) -> Optional[str]:
    """"core" or "extra" from a declaration, or None when it did not say.

    Anything else is treated as "did not say" rather than as an error: a typo
    should fall back to the default ranking, not stop a working tool loading.
    """
    text = str(value or "").strip().lower()
    return text if text in ("core", "extra") else None


def _opt_text(value) -> Optional[str]:
    text = str(value or "").strip()
    return text or None


@dataclass
class PluginRecord:
    name: str
    description: str = ""
    parameters: dict = field(default_factory=lambda: dict(_DEFAULT_PARAMS))
    run: Optional[Callable] = None
    file: str = ""
    valid: bool = False
    error: str = ""
    settings: Optional[dict] = None   # optional PLUGIN_SETTINGS schema (config fields)
    behavior: Optional[str] = None    # None = the API's default (blocking)
    scheduling: Optional[str] = None  # None = the API's default (WHEN_IDLE)
    # Read by providers/schema.py when a small model gets a tool budget; never
    # sent to any API — main.py strips both before the Gemini config is built.
    #   tier   "core" | "extra" — this file's own opinion of whether it should
    #          survive a tight budget, instead of that being decided by the
    #          order files happen to be discovered in.
    #   brief  a short description used in place of the long one when a budget
    #          is in force. Nothing is deleted: Gemini still gets the full text.
    tier: Optional[str] = None
    brief: Optional[str] = None
    user_root: Optional[Path] = None
    user_digest: str = ""


class PluginRegistry:
    def __init__(self, plugins: dict[str, PluginRecord], logger: Callable[[str], None],
                 notify: Callable[[str], None] | None = None):
        self._plugins = plugins          # name -> PluginRecord, VALID entries only
        self._all_records: list[PluginRecord] = []   # valid + invalid, for UI listing
        self._logger = logger
        # Where user-facing notices go. `logger` is the console transcript and
        # carries everything; `notify` reaches the activity log, so only things
        # the user has to know about are sent to it. Defaults to dropping them,
        # which keeps every existing single-sink caller working unchanged.
        self._notify = notify or (lambda _msg: None)

    def _approved_now(self, rec: PluginRecord) -> bool:
        if rec.user_root is None:
            return True
        if rec.run is None:
            return False  # enabled after startup: restart required
        try:
            from core.user_plugin_approval import approved_source
            raw = approved_source(rec.user_root, rec.name)
            return hashlib.sha256(raw).hexdigest() == rec.user_digest
        except Exception:
            return False

    # -- called by main.py at LiveConnectConfig build time --
    def get_tool_declarations(self) -> list[dict]:
        decls = []
        for name, rec in self._plugins.items():
            if get_plugin_enabled(name) and self._approved_now(rec):
                decl = {
                    "name": rec.name,
                    "description": rec.description,
                    "parameters": rec.parameters,
                }
                if rec.behavior:
                    decl["behavior"] = rec.behavior
                # Budget metadata. NOT part of any API's schema — main.py calls
                # providers.schema.strip_meta() before the Gemini config is
                # built, and budget() consumes them on the local-engine path.
                if rec.tier:
                    decl["tier"] = rec.tier
                if rec.brief:
                    decl["brief"] = rec.brief
                decls.append(decl)
        return decls

    def has(self, name: str) -> bool:
        return name in self._plugins

    def scheduling(self, name: str) -> Optional[str]:
        """How this plugin's result should re-enter the conversation, if it said."""
        rec = self._plugins.get(name)
        return rec.scheduling if rec else None

    # -- called by main.py from _execute_tool's else branch --
    def run(self, name: str, parameters: dict, player=None, session_memory=None) -> str:
        rec = self._plugins.get(name)
        if rec is None or not rec.valid:
            return f"Plugin '{name}' is not available."
        if not get_plugin_enabled(name):
            return f"The '{name}' plugin is currently disabled."
        if not self._approved_now(rec):
            return "Kullanıcı eklentisi onaylanmamış, değişmiş veya yeniden başlatma bekliyor."
        try:
            from core.action_loader import coerce_parameters
            clean = coerce_parameters(parameters, rec.parameters)
            return outcome.result_text(name, _call_run(rec.run, clean, player, session_memory))
        except Exception as e:
            self._logger(f"Plugin '{name}' crashed during run(): {e}")
            self._notify(f"Plugin '{name}' failed — see the console for details.")
            traceback.print_exc()
            return f"Sir, the '{name}' plugin failed: {e}"

    # -- called by ui.py's settings tab to render per-plugin config forms --
    def settings_schemas(self) -> list[dict]:
        """One entry per settings SECTION, for enabled plugins that declare a
        PLUGIN_SETTINGS schema. Sections are deduped by namespace so a suite of
        plugins sharing one namespace (e.g. the printer trio) shows a single
        form. Current stored values are merged in so the UI can pre-fill fields.
        """
        seen: set[str] = set()
        out: list[dict] = []
        for name, rec in self._plugins.items():
            if not rec.settings or not get_plugin_enabled(name) or not self._approved_now(rec):
                continue
            ns = rec.settings.get("namespace") or rec.name
            if ns in seen:
                continue
            seen.add(ns)
            out.append({
                "plugin":    rec.name,
                "namespace": ns,
                "title":     rec.settings.get("title") or rec.name,
                "fields":    rec.settings.get("fields", []),
                "values":    get_plugin_config(ns),
                "action":    rec.settings.get("action"),   # optional test/connect button
            })
        return out

    # -- called by ui.py's Plugin Manager overlay --
    def list_for_ui(self) -> list[dict]:
        out = []
        for rec in self._all_records:
            out.append({
                "name": rec.name,
                "description": rec.description,
                "file": rec.file,
                "valid": rec.valid,
                "error": rec.error,
                "enabled": get_plugin_enabled(rec.name) if rec.valid else False,
                "external": rec.user_root is not None,
                "loaded": self._approved_now(rec) if rec.valid else False,
            })
        return out


def _call_run(run_fn, parameters, player, session_memory):
    """Invoke run() passing only the kwargs it actually declares (or all of them
    if it has **kwargs), so a minimal `def run(parameters):` plugin still works."""
    sig = inspect.signature(run_fn)
    has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
    kwargs = {}
    if has_var_kw or "player" in sig.parameters:
        kwargs["player"] = player
    if has_var_kw or "session_memory" in sig.parameters:
        kwargs["session_memory"] = session_memory
    return run_fn(parameters, **kwargs)


def _validate(module, filename: str) -> PluginRecord:
    """Returns a PluginRecord; .valid=False + .error set on any problem. Never raises."""
    plugin_meta = getattr(module, "PLUGIN", None)
    if not isinstance(plugin_meta, dict):
        return PluginRecord(name=Path(filename).stem, file=filename,
                             error="Missing PLUGIN dict constant.")

    name = plugin_meta.get("name")
    if not isinstance(name, str) or not _NAME_RE.match(name):
        return PluginRecord(name=str(name or Path(filename).stem), file=filename,
                             error="PLUGIN['name'] missing or not a valid identifier "
                                   "(letters/digits/underscore, must start with letter/underscore).")

    description = plugin_meta.get("description")
    if not isinstance(description, str) or not description.strip():
        return PluginRecord(name=name, file=filename,
                             error="PLUGIN['description'] missing or empty.")

    parameters = plugin_meta.get("parameters", _DEFAULT_PARAMS)
    if not isinstance(parameters, dict) or parameters.get("type") != "OBJECT":
        return PluginRecord(name=name, file=filename,
                             error="PLUGIN['parameters'] must be a dict with \"type\": \"OBJECT\".")

    run_fn = getattr(module, "run", None)
    if not callable(run_fn):
        return PluginRecord(name=name, file=filename,
                             error="Missing callable run(parameters, ...) function.")

    # Optional, self-describing settings schema (rendered by the settings UI).
    # A malformed schema is ignored, never fatal — the plugin still loads.
    settings = getattr(module, "PLUGIN_SETTINGS", None)
    if not (isinstance(settings, dict) and isinstance(settings.get("fields"), list)):
        settings = None

    return PluginRecord(name=name, description=description.strip(), parameters=parameters,
                         run=run_fn, file=filename, valid=True, error="", settings=settings,
                         behavior=_opt_upper(plugin_meta.get("behavior"), _BEHAVIORS),
                         scheduling=_opt_upper(plugin_meta.get("scheduling"), _SCHEDULING),
                         tier=_opt_tier(plugin_meta.get("tier")),
                         brief=_opt_text(plugin_meta.get("brief")))


# The app's own top-level packages. Named explicitly rather than only probed on
# disk, because the case that matters most is the folder being ABSENT: a plugin
# importing core.undo on a build with no core/ at all must still be told to
# update, not to install something called "core".
_FIRST_PARTY = {"core", "memory", "actions", "plugins", "dashboard", "config"}


def _is_first_party(top: str, plugins_dir: Path) -> bool:
    """True when `top` names part of this app rather than a third-party package.

    The disk probe is the second half so a package added to the project later is
    recognised without anyone remembering to edit the set above.
    """
    if top in _FIRST_PARTY:
        return True
    root = plugins_dir.parent
    try:
        return (root / top).is_dir() or (root / f"{top}.py").is_file()
    except OSError:
        return False


def _load_error(path: Path, plugins_dir: Path, exc: Exception) -> str:
    """Turn an import failure into something the person who downloaded the file
    can act on.

    Plugins are shared one file at a time, but some of them sit on a helper —
    anything named with a leading underscore, which this loader deliberately
    skips so it is never treated as a plugin of its own. Download the plugin
    without its helper and Python reports `No module named 'plugins._x'`, which
    is accurate and tells a non-programmer nothing. Naming the missing file, and
    saying it belongs next to this one, turns a support question into a
    thirty-second fix. Nothing here is specific to any plugin: the helper's name
    comes from the exception itself.
    """
    if isinstance(exc, ModuleNotFoundError):
        missing = (getattr(exc, "name", "") or "").split(".")
        if len(missing) == 2 and missing[0] == "plugins" and missing[1].startswith("_"):
            helper = missing[1] + ".py"
            return (f"Needs the shared file '{helper}', which is not in "
                    f"{plugins_dir.name}/. It comes with this plugin — download "
                    f"'{helper}' into the same folder as {path.name} and restart.")
        if missing and missing[0] not in ("plugins",):
            if _is_first_party(missing[0], plugins_dir):
                # 'pip install core' is not merely unhelpful — it is dangerous
                # advice. These names belong to this project, and telling
                # somebody to install a same-named stranger from an index is a
                # supply-chain hazard dressed up as a fix. A plugin written
                # against a newer FRIDAY version reaches this line, and the honest answer
                # is that the app is behind the plugin, not that a package is
                # absent.
                needed = "/".join(missing) + ".py"
                return (f"Needs '{needed}', which is part of this app rather than "
                        f"something to install — your copy doesn't have it, so it "
                        f"comes with a newer version. Update the app; there is "
                        f"nothing to pip install.")
            return (f"Needs a package that is not installed: "
                    f"pip install {missing[0]}")
    return f"Failed to load: {exc}"


def _stamp(path: Path) -> tuple:
    st = path.stat()
    return st.st_mtime_ns, st.st_size


def _running_copy(module_name: str, path: Path):
    """The module already in use for this very file, unless the file changed since. The audit and a rebuilt session
    discover the plugins again; a second copy would have its own locks and job state, and 'dur' would miss the job."""
    module = sys.modules.get(module_name)
    where = getattr(module, "__file__", None)
    if module is None or not where or Path(where).resolve() != path.resolve():
        return None
    now = _stamp(path)
    if getattr(module, "_friday_stamp", now) != now:
        return None
    module._friday_stamp = now
    return module


def discover_plugins(plugins_dir: Path, core_tool_names: set[str],
                      logger: Callable[[str], None] = print,
                      notify: Callable[[str], None] | None = None,
                      user_plugins_dir: Path | None = None) -> PluginRegistry:
    """
    Scans plugins_dir for *.py files (skips files starting with '_', e.g. __init__.py,
    _template.py, and any shared-helper modules an author prefixes with '_').
    Import errors, validation errors, and name collisions are logged and the offending
    file is skipped — they NEVER raise out of this function and never abort the scan
    of remaining files.
    """
    plugins_dir.mkdir(parents=True, exist_ok=True)
    valid: dict[str, PluginRecord] = {}
    all_records: list[PluginRecord] = []

    # FRIDAY's own folder runs only the files FRIDAY ships. A stray .py (a tool learned before
    # learned tools were sandboxed, anything dropped there) is never imported here: it is moved to
    # the user plugin store, unapproved, and can only run in the sandbox after the user approves it.
    from core import shipped_code
    bundled = plugins_dir.resolve() == Path(__file__).resolve().parent.parent / "plugins"
    shipped = shipped_code.shipped(plugins_dir) if bundled else None
    if shipped is not None:
        for stray in shipped_code.strays(plugins_dir):
            try:
                from core.sandbox import learned
                moved = learned.migrate_stray(stray)
                logger(f"Plugin not shipped with FRIDAY: {stray.name} — moved to the user store as "
                       f"'{moved}', waiting for approval (runs only in the sandbox)")
                notify(f"'{stray.stem}' aracı FRIDAY'in içinden çıkarıldı; onaylarsan yalnız sandbox'ta çalışır.") if notify else None
            except Exception as exc:
                logger(f"Plugin not shipped with FRIDAY: {stray.name} — not loaded ({type(exc).__name__})")

    files = sorted(plugins_dir.glob("*.py"), key=lambda p: p.name)  # deterministic order
    for path in files:
        # An older ZIP installation may still have this removed built-in plugin.
        if path.name.startswith("_") or path.name == "chat_draft.py":
            continue
        if shipped is not None and path.name not in shipped:
            continue                       # could not be moved: still never imported
        try:
            module_name = f"plugins.{path.stem}"
            module = _running_copy(module_name, path)
            if module is None:
                spec = importlib.util.spec_from_file_location(module_name, path)
                if spec is None or spec.loader is None:
                    raise ImportError("could not build import spec")
                module = importlib.util.module_from_spec(spec)
                sys.modules[module_name] = module
                stamp = _stamp(path)
                try:
                    spec.loader.exec_module(module)
                except Exception:
                    sys.modules.pop(module_name, None)
                    raise
                module._friday_stamp = stamp

            rec = _validate(module, path.name)

            if rec.valid and rec.name in core_tool_names:
                rec = PluginRecord(name=rec.name, file=path.name,
                                    error=f"Name '{rec.name}' collides with a core tool — rejected.")
            elif rec.valid and rec.name in valid:
                other = valid[rec.name].file
                rec = PluginRecord(name=rec.name, file=path.name,
                                    error=f"Name '{rec.name}' already used by plugin '{other}' — rejected.")

        except Exception as e:
            rec = PluginRecord(name=path.stem, file=path.name,
                                error=_load_error(path, plugins_dir, e))
            traceback.print_exc()

        all_records.append(rec)
        if rec.valid:
            valid[rec.name] = rec
            logger(f"Plugin loaded: {rec.name} ({path.name})")
        else:
            logger(f"Plugin rejected: {path.name} — {rec.error}")

    # Only the real bundled directory opts into the per-user store by default.
    # Custom/test discovery remains isolated unless an explicit path is supplied.
    if user_plugins_dir is None and plugins_dir.resolve() == Path(__file__).resolve().parent.parent / "plugins":
        from core.user_plugin_approval import directory
        user_plugins_dir = directory()
    if user_plugins_dir is not None:
        _discover_user_plugins(user_plugins_dir, core_tool_names, valid, all_records, logger)

    notify = notify or (lambda _msg: None)
    registry = PluginRegistry(valid, logger, notify)
    if user_plugins_dir is not None:
        try:   # a sandboxed plugin's granted tool calls go through the same registry and its checks
            from core.sandbox import manager
            def tool_runner(tool, params):
                rec = registry._plugins.get(tool)
                if rec is not None and rec.user_root is not None:
                    return "Bir kullanıcı eklentisi başka bir kullanıcı eklentisini çağıramaz."
                return registry.run(tool, params)
            manager.configure(tool_runner=tool_runner)
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
    registry._all_records = all_records
    rejected = len(all_records) - len(valid)
    logger(f"Plugin discovery complete: {len(valid)} active, "
           f"{rejected} rejected, {len(all_records)} total.")
    # The activity log is the user's conversation, not a boot transcript: a
    # plugin that loaded correctly is not news, so only a failure surfaces there
    # — and then as one line, because the per-plugin detail is on the console.
    if rejected:
        notify(f"{rejected} plugin(s) could not be loaded — see the console.")
    return registry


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
        rec = PluginRecord(name=name, file=path.name, user_root=root)
        try:
            if name.casefold() in reserved:
                raise ValueError("Yerleşik araç veya eklenti adıyla çakışıyor.")
            raw = approved_source(root, name)
            if not isolated:
                raise ValueError(f"Bu bilgisayarda eklenti yalıtımı yok ({how}); güvenlik için başlatılmadı.")
            meta = declaration(raw)
            parameters = meta.get("parameters", _DEFAULT_PARAMS)
            if not isinstance(parameters, dict) or parameters.get("type") != "OBJECT":
                raise ValueError("PLUGIN['parameters'] geçersiz.")

            def sandboxed_run(parameters, player=None, _name=name):
                return manager.run(_name, parameters, player)
            rec = PluginRecord(name=name, description=str(meta.get("description", "")).strip(),
                               parameters=parameters, run=sandboxed_run, file=path.name, valid=True,
                               behavior=_opt_upper(meta.get("behavior"), _BEHAVIORS),
                               scheduling=_opt_upper(meta.get("scheduling"), _SCHEDULING),
                               tier=_opt_tier(meta.get("tier")) or "extra", brief=_opt_text(meta.get("brief")),
                               user_root=root, user_digest=hashlib.sha256(raw).hexdigest())
            if not get_plugin_enabled(name):
                rec.description = "Kullanıcı eklentisi kapalı."
            valid[name] = rec
            reserved.add(name.casefold())
        except Exception as exc:
            reason = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
            rec = PluginRecord(name=name, file=path.name, user_root=root,
                               error=f"Kullanıcı eklentisi yüklenmedi: {reason[:200]}")
        records.append(rec)
        logger(f"User plugin: {path.name} — {'registered (sandboxed)' if rec.valid else 'not loaded: ' + rec.error}")
