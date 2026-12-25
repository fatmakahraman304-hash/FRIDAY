"""
Action discovery, validation, and dispatch — the built-in twin of plugin_loader.

Every actions/*.py that exposes a module-level ``TOOL`` dict is auto-discovered
here, exactly like a drop-in plugin, so main.py never has to hardcode a tool
declaration or a dispatch branch for it. Adding a new bundled action is then the
same one-file operation as writing a plugin: define ``TOOL`` and a handler.

``TOOL`` shape (see actions/open_app.py for a live example):

    TOOL = {
        "name":        "open_app",              # unique, ^[a-zA-Z_][a-zA-Z0-9_]{0,63}$
        "description":  "...",                   # what Gemini reads to route the call
        "parameters":  {"type": "OBJECT", ...}, # Gemini function-declaration schema
        "handler":      open_app,                # the callable to run
    }

The handler is invoked through signature introspection: it receives ``parameters``
plus whichever of ``player`` / ``speak`` / ``response`` / ``session_memory`` it
actually declares — so existing action signatures work unchanged.

Discovery runs once at startup; import errors, validation errors, and name
collisions are logged and the offending file is skipped — they NEVER raise out
of discover_actions() and never abort the scan of the remaining files.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

from core import one_load, outcome

import json
import math
import inspect
import re
import traceback
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Callable, Optional

_NAME_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,63}$")
_DEFAULT_PARAMS = {"type": "OBJECT", "properties": {}}
_CTX_KEYS = ("player", "speak", "response", "session_memory")


# A tool may declare that the model should NOT be held up waiting for it.
# `behavior` goes to the API with the declaration; `scheduling` decides when the
# eventual result is allowed back into the conversation:
#   WHEN_IDLE  — wait for a gap in the speech (the sane default)
#   SILENT     — record it, do not prompt a reply (the tool already announced)
#   INTERRUPT  — cut in immediately (only when the answer cannot wait)
_BEHAVIORS = ("BLOCKING", "NON_BLOCKING")
_SCHEDULING = ("WHEN_IDLE", "SILENT", "INTERRUPT")


# Keys this project puts on a declaration for its own bookkeeping. They live
# here because this file documents what a TOOL dict may contain, and both
# loaders produce them.
#
# THEY MUST NEVER REACH A VENDOR. Gemini validates function declarations
# against a fixed schema and an unknown field is an error, not something it
# ignores — so main.py calls strip_meta() before building the Live config.
#
# The definition is here rather than in providers/schema.py, which is the only
# other place that cares, because main.py must be able to strip them WITHOUT
# importing providers: a default install never loads that package, and the
# measured cost of deciding not to is the release's headline number.
META_KEYS = ("tier", "brief")


def strip_meta(decls):
    """Declarations without META_KEYS. Non-dict entries pass through untouched;
    a declaration carrying none is returned as the same object, so what an API
    receives is byte-for-byte what it received before these keys existed."""
    out = []
    for decl in decls:
        if isinstance(decl, dict) and any(k in decl for k in META_KEYS):
            out.append({k: v for k, v in decl.items() if k not in META_KEYS})
        else:
            out.append(decl)
    return out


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
class ActionRecord:
    name: str
    description: str = ""
    parameters: dict = field(default_factory=lambda: dict(_DEFAULT_PARAMS))
    handler: Optional[Callable] = None
    file: str = ""
    valid: bool = False
    error: str = ""
    behavior: Optional[str] = None     # None = the API's default (blocking)
    scheduling: Optional[str] = None   # None = the API's default (WHEN_IDLE)
    # Read by providers/schema.py when a small model gets a tool budget; never
    # sent to any API — main.py strips both before the Gemini config is built.
    #   tier   "core" | "extra" — this file's own opinion of whether it should
    #          survive a tight budget, instead of that being decided by the
    #          order files happen to be discovered in.
    #   brief  a short description used in place of the long one when a budget
    #          is in force. Nothing is deleted: Gemini still gets the full text.
    tier: Optional[str] = None
    brief: Optional[str] = None


class ActionRegistry:
    def __init__(self, actions: dict[str, ActionRecord], logger: Callable[[str], None]):
        self._actions = actions          # name -> ActionRecord, VALID entries only
        self._all_records: list[ActionRecord] = []
        self._logger = logger

    # -- called by main.py at LiveConnectConfig build time --
    def get_tool_declarations(self) -> list[dict]:
        out = []
        for rec in self._actions.values():
            decl = {"name": rec.name, "description": rec.description,
                    "parameters": rec.parameters}
            if rec.behavior:
                decl["behavior"] = rec.behavior
            # Budget metadata. NOT part of any API's schema — main.py calls
            # providers.schema.strip_meta() before the Gemini config is built,
            # and budget() consumes them on the local-engine path.
            if rec.tier:
                decl["tier"] = rec.tier
            if rec.brief:
                decl["brief"] = rec.brief
            out.append(decl)
        return out

    def has(self, name: str) -> bool:
        return name in self._actions

    def scheduling(self, name: str) -> Optional[str]:
        """How this action's result should re-enter the conversation, if it said."""
        rec = self._actions.get(name)
        return rec.scheduling if rec else None

    def cleaned(self, name: str, parameters: dict) -> dict:
        """The arguments as the tool will get them. Whatever judges a call must look at these, not at what the model sent."""
        rec = self._actions.get(name)
        return coerce_parameters(parameters, rec.parameters) if rec else dict(parameters or {})

    def schema(self, name: str) -> dict | None:
        rec = self._actions.get(name)
        return rec.parameters if rec else None

    def handler(self, name: str):
        rec = self._actions.get(name)
        return rec.handler if rec else None

    def names(self) -> set[str]:
        return set(self._actions.keys())

    # -- called by main.py from _execute_tool --
    def run(self, name: str, parameters: dict, ctx: dict | None = None) -> str:
        rec = self._actions.get(name)
        if rec is None or not rec.valid:
            return f"Action '{name}' is not available."
        from core import hold
        parameters = coerce_parameters(parameters, rec.parameters)     # what is judged and what runs are the same words
        held = hold.refuse(name, parameters)
        if held:
            return held
        try:
            return outcome.result_text(name, _call_handler(rec.handler, parameters, ctx or {},
                                                           schema=rec.parameters))
        except Exception as e:
            self._logger(f"Action '{name}' crashed during run(): {e}")
            traceback.print_exc()
            return outcome.crashed(name, e)


def coerce_parameters(parameters, schema: dict | None) -> dict:
    """Make what the model sent match the declared schema before a handler sees it.

    Models sometimes send ``null`` for an optional argument, a number where a
    string was declared, or a one-item list for a string. Handlers written as
    ``params.get("action", "").lower()`` then crash on ``None.lower()`` and the
    user hears "tool failed". Here: ``None`` values are dropped (so the
    handler's own default applies), scalars become strings where a STRING was
    declared, a list of scalars is joined for a STRING, and numeric strings are
    turned into numbers for INTEGER/NUMBER. Days, clocks and amounts said in
    words become what the field asks for (core/turkish.py). Unknown keys pass through untouched.
    Never raises; anything it cannot fix is passed on as it was."""
    if not isinstance(parameters, dict):
        return {}
    props = (schema or {}).get("properties") or {}
    out = {}
    for key, value in _in_own_fields(parameters, props).items():
        if value is None:
            continue
        want = str((props.get(key) or {}).get("type", "")).upper()
        if want in ("NUMBER", "INTEGER") and isinstance(value, str) and not value.strip():
            continue                                               # left empty: the tool's own default
        if want in ("NUMBER", "INTEGER") and isinstance(value, str) and _a_little(value, str((props.get(key) or {}).get("description", ""))):
            continue                                               # "biraz" where the tool has a step of its own
        try:
            if want == "STRING" and not isinstance(value, str):
                if isinstance(value, bool):
                    value = "true" if value else "false"
                elif isinstance(value, (int, float)):
                    value = str(value)
                elif isinstance(value, (dict, list)) and "json" in str((props.get(key) or {}).get("description", "")).lower():
                    value = json.dumps(value, ensure_ascii=False)  # the field is JSON written as text: the object says the same
                elif isinstance(value, (list, tuple)) and all(
                        isinstance(v, (str, int, float)) for v in value):
                    value = " ".join(str(v) for v in value)
            elif (want == "ARRAY" and isinstance(value, str)
                  and str(((props.get(key) or {}).get("items") or {}).get("type", "")).upper()
                  in ("STRING", "INTEGER")):
                # "iPhone 16, Galaxy S25" for a list of strings: a str would be
                # iterated character by character by the handler. Lists of
                # objects are left alone — their handlers parse JSON text.
                parts = [x.strip() for x in re.split(r",|;|\n| vs\.? | ve | and ", value) if x.strip()]
                if str(props[key]["items"]["type"]).upper() == "INTEGER":
                    nums = [int(x) for x in parts if x.lstrip("-").isdigit()]
                    value = nums if len(nums) == len(parts) else value
                else:
                    value = parts or [value]
            elif want == "INTEGER" and isinstance(value, str) and value.strip().lstrip("-").isdigit():
                value = int(value.strip())
            elif want == "INTEGER" and isinstance(value, float) and value.is_integer():
                value = int(value)
            elif want == "NUMBER" and isinstance(value, str):
                try:
                    t = value.strip()
                    value = float(t.replace(".", "").replace(",", ".") if re.fullmatch(r"-?\d{1,3}(\.\d{3})+,\d+", t) else t.replace(",", "."))      # 1.250,50
                except ValueError:
                    value = _said_number(key, value, props)
            elif want == "INTEGER" and isinstance(value, str):
                said = _said_number(key, value, props)
                value = int(said) if isinstance(said, float) and said.is_integer() else value
            elif want == "STRING" and isinstance(value, str) and value.strip():
                from core import turkish
                value = turkish.text_field(key, _as_declared(key, value, props.get(key) or {}), str((props.get(key) or {}).get("description", "")))      # "haftaya cuma" → the day the field asks for
            elif want == "ARRAY" and isinstance(value, (list, tuple)):
                value = [v for v in value if v is not None]
                if str(((props.get(key) or {}).get("items") or {}).get("type", "")).upper() == "STRING":
                    value = [str(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v for v in value]
            elif want == "BOOLEAN" and isinstance(value, (int, float)) and not isinstance(value, bool) and value in (0, 1):
                value = bool(value)
            elif want == "BOOLEAN" and isinstance(value, str) and not value.strip():
                continue                                           # left empty: the tool's own default
            elif want == "BOOLEAN" and isinstance(value, str):
                low = value.strip().lower()
                if low in ("true", "1", "yes", "evet", "on"):
                    value = True
                elif low in ("false", "0", "no", "hayır", "hayir", "off"):
                    value = False
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
        out[key] = value
    try:
        from core import turkish
        out.update(turkish.night_fields(parameters, props))         # "yarın" and "gece 12" in two fields are one moment
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    return out


# Words for one and the same step. Only when a tool has exactly one of them is another taken for it ("create" where a tool
# says "save"); with two of them ("stop" and "close") the tool answers itself. Clearing everything is in none of the rows.
_SAME_STEP = (("start", "open", "on", "begin", "enable", "turn_on", "baslat", "ac"), ("stop", "close", "off", "end", "disable", "turn_off", "finish", "kapat", "bitir", "durdur"),
              ("add", "create", "new", "save", "set", "ekle", "olustur", "kaydet", "yaz"), ("remove", "delete", "cancel", "forget", "sil", "kaldir", "iptal", "iptal_et", "unut"),
              ("list", "listele", "show_all", "goster", "show"), ("show", "view", "display", "goster"), ("status", "state", "durum", "info", "report", "rapor"), ("done", "complete", "finish", "tamamla", "bitti"),
              ("edit", "update", "change", "modify", "degistir", "guncelle"), ("search", "find", "ara", "bul"), ("next", "sonraki", "ileri"), ("prev", "previous", "onceki"), ("run", "calistir", "execute", "start", "baslat"),
              ("cancel", "iptal", "stop", "durdur"), ("summarize", "summary", "ozet", "ozetle"))
_SAME_WORD = {"today": ("bugun",), "yesterday": ("dun",), "tomorrow": ("yarin",), "week": ("hafta", "bu hafta", "haftalik"), "month": ("ay", "bu ay", "aylik"), "all": ("hepsi", "tumu", "hepsini"),
              "up": ("yukari",), "down": ("asagi",), "left": ("sol", "sola"), "right": ("sag", "saga"), "light": ("acik", "aydinlik"), "dark": ("koyu", "karanlik"), "easy": ("kolay",),
              "medium": ("orta",), "hard": ("zor",), "doors": ("kapi", "kapilar", "pencere"), "alarms": ("alarm", "alarmlar", "duman", "gaz"), "presence": ("gelis", "karsilama", "varlik"),
              "news": ("haber", "haberler"), "weather": ("hava", "hava durumu"), "todo": ("yapilacaklar", "liste"), "system": ("sistem",), "books": ("kitap", "kitaplar", "kitaplik")}


def _options(spec: dict) -> list[str]:
    """The words a field may hold: its enum, or "add | list | remove" in its description."""
    if spec.get("enum"):
        return [str(v) for v in spec["enum"]]
    about = str(spec.get("description") or "")
    return [m[1] for part in about.split("|") if (m := re.match(r"\s*(?:[\wçğıöşü]+:\s*)?([a-z][a-z0-9_]*)", part))] if " | " in about else []


# What the same thing is called in one tool and another. "zamanlayıcılardan çayı durdur" came as cancel(label="çay"); the field is
# called name, so nothing was named, and nothing named means all of them.
_SAME_FIELD = (("name", "label", "title", "ad", "isim"), ("text", "message", "message_text", "content", "body", "metin", "mesaj"), ("query", "q", "search", "question", "soru", "topic"),
               ("url", "link", "address", "adres"), ("date", "day", "gun", "tarih"), ("time", "at", "clock", "hour", "saat"), ("path", "file_path", "filepath", "file", "folder", "directory", "dosya"),
               ("minutes", "mins", "duration", "duration_minutes", "dakika"), ("seconds", "secs", "duration_seconds", "saniye"), ("amount", "value", "price", "sum", "tutar"),
               ("action", "operation", "op", "command", "step"), ("receiver", "recipient", "to", "contact", "person", "name", "kime"), ("city", "location", "place", "sehir"),
               ("app_name", "app", "application", "uygulama"), ("device", "target", "cihaz"), ("project", "project_name", "proje"), ("item", "task", "todo", "text", "madde"),
               ("level", "percent", "brightness", "volume", "value"), ("note", "text", "comment", "not"), ("name", "item", "target", "what"),
               ("platform", "app", "application", "service", "channel"), ("device", "to", "target"), ("what", "description", "desc", "aciklama", "name", "title"),
               ("query", "title", "video"), ("project", "name", "title"), ("topic", "name", "deck", "title", "konu"))


def _in_own_fields(parameters: dict, props: dict) -> dict:
    """A value under another name for one of this tool's fields goes there too, when there is exactly one free field it can mean."""
    odd = [k for k, v in parameters.items() if k not in props and v not in (None, "", [], {})] if props else []
    if not odd:
        return parameters
    out = dict(parameters)
    for key in odd:
        fit = {f for row in _SAME_FIELD if str(key).lower() in row for f in row if f in props and out.get(f) in (None, "")}
        near = [f for row in _SAME_FIELD if str(key).lower() in row for f in row if f in fit]
        if len(fit) == 1 or (near and [r for r in _SAME_FIELD if str(key).lower() == r[0] and near[0] in r]):
            out[near[0]] = out.pop(key)
    return out


@lru_cache(maxsize=256)
def _source(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError:
        return ""


def not_used(handler, args: dict, schema: dict | None) -> str:
    """'' or a line for the model: these fields said something and nothing read them."""
    props = (schema.get("properties") or {}) if isinstance(schema, dict) else {}
    odd = [k for k, v in (args or {}).items() if k not in props and v not in (None, "", [], {}, False)] if props else []
    text = _source(getattr(getattr(handler, "__code__", None), "co_filename", "") or "") if odd else ""
    odd = [k for k in odd if text and not re.search(rf"""["']{re.escape(k)}["']""", text)]      # some tools also read an older name
    return f"\n[NOT USED: {', '.join(f'{k} = {str(args[k])[:40]!r}' for k in odd)} — this tool has no such field. Its fields: {', '.join(props)}. If that mattered, say so or call again.]" if odd else ""


def lost_target(tool: str, args: dict, schema: dict | None) -> str:
    """'' or what to send back when something is to be removed or stopped, and the only thing that says what stands in a field this tool does not have."""
    props = (schema.get("properties") or {}) if isinstance(schema, dict) else {}
    odd = [k for k, v in (args or {}).items() if k not in props and v not in (None, "", [], {}, False)]
    named = [k for k, v in (args or {}).items() if k in props and k not in ("action", "op", "mode") and v not in (None, "", [], {})]
    if not odd or named or not props:
        return ""
    fields = [k for k in props if k not in ("action", "op", "mode")]
    return (f"NOT EXECUTED: {tool} has no field called {', '.join(map(repr, odd))}, so it would have been done to all of them or to the wrong one. "
            f"Its fields: {', '.join(fields)}. Call it again with the right one.") if fields else ""


def unknown_step(tool: str, args: dict, schema: dict | None) -> str:
    """'' or what to send back when the call names a step this tool does not have, with the steps it does have."""
    step, spec = str((args or {}).get("action") or "").strip(), ((schema.get("properties") or {}).get("action") or {}) if isinstance(schema, dict) else {}
    options = _options(spec)
    if not step or len(options) < 2 or step in options or step.lower() in str(spec.get("description") or "").lower():
        return ""
    return f"NOT EXECUTED: {tool} has no step called '{step[:40]}'. Its steps: {', '.join(options)}. Use the one that answers the user, or say what you cannot do."


def _as_declared(key: str, value: str, spec: dict) -> str:
    """The declared word meant by another one for the same thing; the value itself when that is not certain."""
    options = _options(spec)
    if not options or len(value) > 24:
        return value
    from core import turkish
    said = turkish.fold(value)
    if value in options or said.replace(" ", "_") in options:
        return value if value in options else said.replace(" ", "_")
    if re.search(rf"(?<![\w]){re.escape(value.lower())}(?![\w])", str(spec.get("description") or "").lower()):
        return value                                               # the description itself speaks of it
    if key == "action":
        word = said.replace(" ", "_")
        fit = {o for row in _SAME_STEP if word in row for o in options if o in row}
        return fit.pop() if len(fit) == 1 else value
    return next((o for o in options if said in _SAME_WORD.get(o, ())), value)


def _a_little(value: str, about: str) -> bool:
    from core import turkish
    return bool(re.search("default|varsayılan", about.lower())) and turkish.fold(value) in turkish.VAGUE


def _said_number(key: str, value: str, props: dict):
    """"yüzde otuz", "iki", "yarım saat" (for minutes), "300 cm" (for metres) → the number; what is not certain stays as it came."""
    from core import turkish
    got = turkish.number_field(key, value, str((props.get(key) or {}).get("description", "")))
    return value if got is None else got


def not_numbers(parameters: dict, schema: dict | None) -> str:
    """'' or what to send back when a field holds something else than it was declared to: "iki saat" for a number, an object for a text,
    "belki" for a yes/no. Said once here, so that no tool stumbles over it with a Python error, and none quietly works with a guess."""
    props = (schema or {}).get("properties") or {}
    numbers, others = [], []
    for key, value in (parameters or {}).items():
        spec = props.get(key) or {}
        want, shown = str(spec.get("type", "")).upper(), f"{key} = {str(value)[:40]!r}"
        if want in ("NUMBER", "INTEGER"):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                numbers.append(shown)
        elif want == "STRING" and not isinstance(value, str):
            others.append(f"{shown} is not a text")
        elif want == "BOOLEAN" and not isinstance(value, bool):
            others.append(f"{shown} is not true or false")
        elif want == "ARRAY":
            inside = str((spec.get("items") or {}).get("type", "")).upper()
            if not isinstance(value, (list, tuple, str)) or (inside == "STRING" and not isinstance(value, str)
                                                             and not all(isinstance(v, str) for v in value)):
                others.append(f"{shown} is not a list of {'texts' if inside == 'STRING' else 'values'}")
    wrong = ([f"{', '.join(numbers)} is not a number. Send digits in the unit the field asks for"] if numbers else []) + others
    return (f"NOT EXECUTED: {'; '.join(wrong)}, or ask the user in one sentence; do not guess." if numbers and not others else
            f"NOT EXECUTED: {'; '.join(wrong)}. Send each field in the form it asks for; do not guess." if wrong else "")


def _call_handler(fn: Callable, parameters: dict, ctx: dict, schema: dict | None = None) -> str:
    """Invoke the handler passing only the context kwargs it actually declares
    (or all of them if it has **kwargs), so each action's existing signature
    works unchanged."""
    sig = inspect.signature(fn)
    has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
    kwargs = {}
    for key in _CTX_KEYS:
        if has_var_kw or key in sig.parameters:
            kwargs[key] = ctx.get(key)
    # Every path into a handler goes through here, so this is where a model's
    # null or mistyped argument is fixed — see coerce_parameters.
    clean = coerce_parameters(parameters, schema)
    return not_numbers(clean, schema) or fn(parameters=clean, **kwargs)


def _validate(module, filename: str) -> ActionRecord:
    """Returns an ActionRecord; .valid=False + .error set on any problem. Never raises."""
    tool = getattr(module, "TOOL", None)
    if not isinstance(tool, dict):
        return ActionRecord(name=Path(filename).stem, file=filename,
                            error="No module-level TOOL dict (not a discoverable action).")

    name = tool.get("name")
    if not isinstance(name, str) or not _NAME_RE.match(name):
        return ActionRecord(name=str(name or Path(filename).stem), file=filename,
                            error="TOOL['name'] missing or not a valid identifier.")

    description = tool.get("description")
    if not isinstance(description, str) or not description.strip():
        return ActionRecord(name=name, file=filename,
                            error="TOOL['description'] missing or empty.")

    parameters = tool.get("parameters", _DEFAULT_PARAMS)
    if not isinstance(parameters, dict) or parameters.get("type") != "OBJECT":
        return ActionRecord(name=name, file=filename,
                            error="TOOL['parameters'] must be a dict with \"type\": \"OBJECT\".")

    handler = tool.get("handler")
    if not callable(handler):
        return ActionRecord(name=name, file=filename,
                            error="TOOL['handler'] missing or not callable.")

    return ActionRecord(name=name, description=description.strip(), parameters=parameters,
                        handler=handler, file=filename, valid=True, error="",
                        behavior=_opt_upper(tool.get("behavior"), _BEHAVIORS),
                        scheduling=_opt_upper(tool.get("scheduling"), _SCHEDULING),
                        tier=_opt_tier(tool.get("tier")),
                        brief=_opt_text(tool.get("brief")))


def discover_actions(actions_dir: Path, reserved_names: set[str] | None = None,
                     logger: Callable[[str], None] = print) -> ActionRegistry:
    """
    Scans actions_dir for *.py files (skips files starting with '_'). A file is
    only treated as an action if it exposes a module-level TOOL dict; files
    without one (shared helpers, capture-only modules) are silently ignored.
    Import/validation errors and name collisions are logged and the file is
    skipped — they NEVER raise out of this function.
    """
    reserved = reserved_names or set()
    actions_dir.mkdir(parents=True, exist_ok=True)
    valid: dict[str, ActionRecord] = {}
    all_records: list[ActionRecord] = []

    from core import shipped_code
    bundled = actions_dir.resolve() == Path(__file__).resolve().parent.parent / "actions"
    shipped = shipped_code.shipped(actions_dir) if bundled else None
    files = sorted(actions_dir.glob("*.py"), key=lambda p: p.name)  # deterministic order
    for path in files:
        if path.name.startswith("_"):
            continue
        if shipped is not None and path.name not in shipped:
            print(f"[Actions] {path.name} was not shipped with FRIDAY — not imported")
            continue
        try:
            module_name = f"actions.{path.stem}"
            # Reuse the already-imported module when present so handlers are the
            # same objects the rest of the app holds.
            module = one_load.load(module_name, path, reload_changed=False)

            if getattr(module, "TOOL", None) is None:
                continue   # not an action file — a helper/capture-only module

            rec = _validate(module, path.name)

            if rec.valid and rec.name in reserved:
                rec = ActionRecord(name=rec.name, file=path.name,
                                   error=f"Name '{rec.name}' collides with a reserved core tool — rejected.")
            elif rec.valid and rec.name in valid:
                other = valid[rec.name].file
                rec = ActionRecord(name=rec.name, file=path.name,
                                   error=f"Name '{rec.name}' already used by action '{other}' — rejected.")

        except Exception as e:
            rec = ActionRecord(name=path.stem, file=path.name,
                               error=f"Failed to load: {e}")
            traceback.print_exc()

        all_records.append(rec)
        if rec.valid:
            valid[rec.name] = rec
            logger(f"Action loaded: {rec.name} ({path.name})")
        else:
            # Only log a rejection if the file actually tried to be an action.
            logger(f"Action rejected: {path.name} — {rec.error}")

    registry = ActionRegistry(valid, logger)
    registry._all_records = all_records
    logger(f"Action discovery complete: {len(valid)} active.")
    return registry
