"""The tools in actions/: found, checked, and called. The plugin loader (core/plugin_loader.py) builds on this.

A tool is a file with a `TOOL` in it, and nothing else has to be told about it:

    TOOL = {"name": "open_app", "description": "what the model reads to choose it", "parameters": {"type": "OBJECT", …}, "handler": open_app}

Its function gets `parameters`, and `player` (the window) and `speak` when it asks for them by name. A file that cannot be used is named in the log with the reason
and left out; it never keeps the others, or the app, from starting.
"""
from __future__ import annotations

import inspect
import json
import math
import re
import traceback
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Callable, Optional

from core import one_load, outcome
from core.swallowed import note as _swallowed

_NAME = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]{0,63}")          # what the Gemini API takes for a name
NO_PARAMETERS = {"type": "OBJECT", "properties": {}}

# A tool that takes long may say behavior="NON_BLOCKING": the model talks on, and `scheduling` says how the answer comes back into the talk — when it is quiet
# (WHEN_IDLE), without a word (SILENT, the tool told it already) or at once (INTERRUPT).
_CHOICES = {"behavior": ("BLOCKING", "NON_BLOCKING"), "scheduling": ("WHEN_IDLE", "SILENT", "INTERRUPT")}


@dataclass
class Tool:
    """One tool or plugin, or a file that wanted to be one: then `valid` is False and `error` says why."""
    name: str
    description: str = ""
    parameters: dict = field(default_factory=lambda: dict(NO_PARAMETERS))
    run: Optional[Callable] = None
    file: str = ""
    valid: bool = False
    error: str = ""
    behavior: Optional[str] = None               # None: as the API does it when nothing is said
    scheduling: Optional[str] = None
    settings: Optional[dict] = None              # a plugin's own fields on the settings page
    user_root: Optional[Path] = None             # the user's own plugin: the folder it lives in, and what its file was when it was approved
    user_digest: str = ""


class Registry:
    """The usable tools by name. A tool that was switched off or changed is judged at every question (`usable`), so nothing has to be read again."""

    WORD = "Action"

    def __init__(self, tools: dict[str, Tool], logger: Callable[[str], None], records: list[Tool] | None = None):
        self._tools, self._log = tools, logger
        self._all_records = list(tools.values()) if records is None else records          # with the ones that could not be used

    def refusal(self, name: str) -> str:
        """Why this tool may not run now, "" when it may."""
        return "" if self._tools[name].valid else f"{self.WORD} '{name}' is not available."

    def get_tool_declarations(self) -> list[dict]:
        """What the model is told of them."""
        return [{"name": tool.name, "description": tool.description, "parameters": tool.parameters, **({"behavior": tool.behavior} if tool.behavior else {})}
                for name, tool in self._tools.items() if not self.refusal(name)]

    def names(self) -> set[str]:
        return set(self._tools)

    def has(self, name: str) -> bool:
        return name in self._tools

    def _of(self, name: str, what: str):
        return getattr(self._tools.get(name), what, None)

    def scheduling(self, name: str) -> Optional[str]:
        return self._of(name, "scheduling")

    def schema(self, name: str) -> dict | None:
        return self._of(name, "parameters")

    def handler(self, name: str):
        return self._of(name, "run")

    def cleaned(self, name: str, parameters: dict) -> dict:
        """The arguments as the tool will get them. Whatever judges a call must look at these, not at what the model sent."""
        return coerce_parameters(parameters, self.schema(name)) if self.has(name) else dict(parameters or {})

    def run(self, name: str, parameters: dict, **context) -> str:
        """Call it and give back what it answers; `context` may hold player and speak."""
        from core import hold
        why = self.refusal(name) if self.has(name) else f"{self.WORD} '{name}' is not available."
        if why:
            return why
        tool = self._tools[name]
        clean = coerce_parameters(parameters, tool.parameters)         # what is judged and what runs are the same words
        if held := hold.refuse(name, clean):
            return held
        try:
            return outcome.result_text(name, call(tool.run, clean, context, tool.parameters))
        except Exception as exc:                 # noqa: BLE001 - told, never thrown at the voice
            traceback.print_exc()
            self.broke(name, exc)
            return outcome.crashed(name, exc)

    def broke(self, name: str, exc: Exception) -> None:
        self._log(f"{self.WORD} '{name}' crashed: {type(exc).__name__}: {exc}")


class ActionRegistry(Registry):
    """The ones that come with FRIDAY."""


def call(function: Callable, parameters: dict, context: dict, schema: dict | None = None):
    """Run a tool's function with its arguments put right, or say which of them cannot be. It gets of the context only what it has a name for."""
    clean = coerce_parameters(parameters, schema)
    if wrong := not_numbers(clean, schema):
        return wrong
    asks = inspect.signature(function).parameters
    all_of_it = any(p.kind is p.VAR_KEYWORD for p in asks.values())
    return function(clean, **{name: context.get(name) for name in ("player", "speak") if all_of_it or name in asks})


# ── the arguments ────────────────────────────────────────────────────────────
def coerce_parameters(parameters, schema: dict | None) -> dict:
    """What the model sent, in the form the tool declared, before the tool sees it. Models send null for what they leave out, a number where a text is asked for, a
    list of one thing for that thing: nulls and empty numbers go (the tool's own default holds then), texts and numbers become each other, "a, b" becomes a list.
    Days, clocks and amounts said in words become what the field asks for (core/turkish.py). A field the tool does not know goes through untouched, and so does
    everything that cannot be put right: `not_numbers` tells that afterwards."""
    if not isinstance(parameters, dict):
        return {}
    props, out = (schema or {}).get("properties") or {}, {}
    for key, value in _in_own_fields(parameters, props).items():
        want = str((props.get(key) or {}).get("type", "")).upper()
        if value is None:
            continue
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
                # "iPhone 16, Galaxy S25" for a list of texts. A list of objects is left alone: its tool reads JSON itself.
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
        except Exception as exc:
            _swallowed(exc)
        out[key] = value
    try:
        from core import turkish
        out.update(turkish.night_fields(parameters, props))         # "yarın" and "gece 12" in two fields are one moment
    except Exception as exc:
        _swallowed(exc)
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


# ── reading the files ────────────────────────────────────────────────────────
def chosen(meta: dict) -> dict:
    """behavior and scheduling as the API knows them; anything else counts as not said."""
    said = {name: str(meta.get(name) or "").strip().upper() for name in _CHOICES}
    return {name: word if word in _CHOICES[name] else None for name, word in said.items()}


def read(meta, function, file: str, word: str) -> Tool:
    """A Tool out of what the file says of itself (`word` is the name of that dict, for the log)."""
    meta = meta if isinstance(meta, dict) else {}
    name, about, parameters = meta.get("name"), meta.get("description"), meta.get("parameters", NO_PARAMETERS)
    wrong = next((text for text, bad in (
        (f"it has no {word} dict", not meta),
        (f"{word}['name'] is missing or cannot be a name (letters, digits and _, no digit first)", not (isinstance(name, str) and _NAME.fullmatch(name))),
        (f"{word}['description'] is missing", not (isinstance(about, str) and about.strip())),
        (f"{word}['parameters'] must be a dict with \"type\": \"OBJECT\"", not (isinstance(parameters, dict) and parameters.get("type") == "OBJECT")),
        ("the function to run is missing", not callable(function))) if bad), "")
    if wrong:
        return Tool(str(name or Path(file).stem), file=file, error=wrong)
    return Tool(name, about.strip(), parameters, function, file, valid=True, **chosen(meta))


def read_folder(folder: Path, load: Callable[[Path], Optional[Tool]], taken: set[str], why: Callable[[Path, Exception], str], skip=()) -> list[Tool]:
    """Every tool in a folder, in the order of the file names. `load` reads one file, or gives None for one that is no tool; a name that is `taken`, or that an
    earlier file has, is refused. In FRIDAY's own folders only the files she came with are ever run."""
    from core import shipped_code
    folder.mkdir(parents=True, exist_ok=True)
    own = folder.resolve().parent == Path(__file__).resolve().parent.parent
    shipped = shipped_code.shipped(folder) if own else None
    out, by = [], {}
    for path in sorted(folder.glob("[!_]*.py"), key=lambda p: p.name):
        if path.name in skip:
            continue
        if shipped is not None and path.name not in shipped:
            print(f"[Araçlar] {folder.name}/{path.name} FRIDAY ile gelmedi; çalıştırılmadı")
            continue
        try:
            tool = load(path)
        except Exception as exc:                 # noqa: BLE001
            traceback.print_exc()
            tool = Tool(path.stem, file=path.name, error=why(path, exc))
        if tool is None:
            continue
        if tool.valid and (tool.name in taken or tool.name in by):
            holder = "a tool of FRIDAY's own" if tool.name in taken else by[tool.name]
            tool = Tool(tool.name, file=path.name, error=f"the name '{tool.name}' already belongs to {holder}")
        if tool.valid:
            by[tool.name] = path.name
        out.append(tool)
    return out


def tell(records: list[Tool], word: str, log: Callable[[str], None]) -> None:
    for tool in records:
        log(f"{word} loaded: {tool.name} ({tool.file})" if tool.valid else f"{word} rejected: {tool.file} — {tool.error}")


def discover_actions(actions_dir: Path, reserved_names: set[str] | None = None, logger: Callable[[str], None] = print) -> ActionRegistry:
    """The registry of a folder's tools. A file without a TOOL is a helper of the others."""
    def load(path: Path) -> Optional[Tool]:
        module = one_load.load(f"actions.{path.stem}", path, reload_changed=False)       # the copy in use: the rest of the app holds its functions
        meta = getattr(module, "TOOL", None)
        return None if meta is None else read(meta, meta.get("handler") if isinstance(meta, dict) else None, path.name, "TOOL")
    records = read_folder(actions_dir, load, reserved_names or set(), lambda _path, exc: f"it could not be loaded: {exc}")
    tell(records, ActionRegistry.WORD, logger)
    tools = {tool.name: tool for tool in records if tool.valid}
    logger(f"Action discovery complete: {len(tools)} active.")
    return ActionRegistry(tools, logger, records)
