"""What an agent in the background may do, decided here and not in its profile: it reads pages strangers have written, and nothing it reads may give it
more than this.

Nothing here acts on the computer or the world, so a profile that asks for such a tool does not get it. Who can reach the web is not told what is
remembered of the user or the computer, or a page could have it sent away inside an address. Files stay in the task's own folder.
"""
from __future__ import annotations

import importlib
import json
import time
from pathlib import Path

from core import outcome

_WEB = {"web_search", "search_web", "fetch_page"}
_PRIVATE = {"recall_memory", "system_snapshot", "windows_power_status"}
_MAX_WRITE = 2_000_000


def _declared(name: str, said: str, needed: tuple = (), **fields) -> dict:
    """A tool as the model is told of it; each field is (type, what it is) or a list of the words it may be."""
    told = {key: {"type": "STRING", "enum": what} if isinstance(what, list) else {"type": what[0], **({"description": what[1]} if what[1:] else {})}
            for key, what in fields.items()}
    return {"name": name, "description": said, "parameters": {"type": "OBJECT", "properties": told, **({"required": list(needed)} if needed else {})}}


_DECLS = {told["name"]: told for told in (
    _declared("search_web", "Search the web: titles, addresses and a line of each result, to choose what to read with fetch_page. Try several wordings, and other languages where the "
              "subject is written about more. news=true: recent news.", ("query",), query=("STRING",), max_results=("INTEGER", "3-15 (8)"), news=("BOOLEAN",)),
    _declared("fetch_page", "Read a web page or an online PDF in full: its own text, not a line from a search. Do this with the best results before you rely on them. Public "
              "http(s) addresses only.", ("url",), url=("STRING", "the whole address, beginning with http"), max_chars=("INTEGER", "how much of it, 2000-40000 (15000)")),
    _declared("notes", "Your notes on this task, kept on the disk. add: one finding with the address it is from; read: all of them. When a task grows long, old results are cut out of what "
              "you see; notes never are, so note whatever the result will need.", ("action",), action=["add", "read"], text=("STRING", "add: the finding and its source")),
    _declared("write_file", "Save a file for the user in this task's folder: a table as CSV, a draft, collected data. The answer says where it is.", ("path", "content"),
              path=("STRING", "a file name, e.g. karsilastirma.csv"), content=("STRING",)),
    _declared("recall_memory", "Look up what is remembered of the user. Without a query: everything.", query=("STRING",)),
    _declared("system_snapshot", "How busy the computer is: processor, memory, disk and battery in per cent, if the user has allowed models to see it (Settings). No device or network "
              "names; whether the internet works is not tried."),
    _declared("windows_power_status", "Which Windows power plan is on and which there are, if the user has allowed models to see it (Settings). Only reads."),
)}
_BORROWED = {                                                  # the ordinary tools of FRIDAY that are safe here, and what they are for here
    "file_processor": "Read, summarise or analyse a file of this task's folder. What the user attached is in inputs/; file_path is given from the folder on.",
    "web_search": "A quick answer put together from a search, with its sources: good for a first look. For evidence read the pages with fetch_page. "
                  "mode: search | news | research | price | compare."}
KNOWN = (*_DECLS, *_BORROWED)


def _inside(root: Path, name: str) -> Path:
    """This file in the task's folder; no path leads out of it."""
    root = root.resolve()
    path = (root / str(name or "")).resolve()
    if not path.is_relative_to(root):
        raise PermissionError("that lies outside this task's folder")
    return path


class TaskTools:
    def __init__(self, workdir: Path, wanted, log=print):
        self.workdir, self._log, self._tools = Path(workdir), log, {}
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.on_page = None                                    # called with (address, document) of every page read: research looks quotes up in it
        asked = list(dict.fromkeys(wanted))
        if refused := [name for name in asked if name not in KNOWN]:
            log(f"[Tasks] arka planda kullanılamayan araçlar: {', '.join(refused)}")
        self.names = [name for name in asked if name in KNOWN and not (name in _PRIVATE and _WEB & set(asked))]

    @property
    def has_web(self) -> bool:
        """May it reach the web? Then it is told nothing private."""
        return not _WEB.isdisjoint(self.names)

    def _tool(self, name: str) -> dict:
        if name not in self._tools:
            tool = getattr(importlib.import_module(f"actions.{name}"), "TOOL", None)
            if not isinstance(tool, dict) or not callable(tool.get("handler")):
                raise RuntimeError(f"actions/{name}.py has no usable TOOL")
            self._tools[name] = tool
        return self._tools[name]

    def declarations(self) -> list[dict]:
        told = []
        for name in self.names:
            try:
                told.append(dict(_DECLS[name]) if name in _DECLS else {"name": name, "description": _BORROWED[name], "parameters": self._tool(name)["parameters"]})
            except Exception as exc:                           # noqa: BLE001 - the others are still there
                self._log(f"[Tasks] {name} kullanılamıyor: {exc}")
        return told

    def execute(self, name: str, args: dict) -> str:
        if name not in self.names:
            return outcome.failed(name, "this agent has no such tool")
        own = {"fetch_page": self._fetch, "search_web": self._search, "notes": self._notes, "write_file": self._write, "recall_memory": self._recall,
               "system_snapshot": self._snapshot, "windows_power_status": self._power}
        try:
            return own[name](dict(args or {})) if name in own else self._borrow(name, dict(args or {}))
        except Exception as exc:                               # noqa: BLE001 - told to the model, which can go another way
            return outcome.failed(name, f"{type(exc).__name__}: {exc}")

    # ── each of them ─────────────────────────────────────────────────────────
    def _borrow(self, name: str, args: dict) -> str:
        from core.action_loader import call
        if name == "file_processor":
            if str(args.get("action") or "").lower() in ("run", "test"):
                return outcome.failed(name, "a background task may not run code")
            if not args.get("file_path"):
                return outcome.failed(name, "which file? file_path is missing")
            args["file_path"] = str(_inside(self.workdir, args["file_path"]))
        tool = self._tool(name)
        said = outcome.result_text(name, call(tool["handler"], args, {}, tool.get("parameters")))
        return said if "<<<UNTRUSTED" in said else outcome.untrusted("file" if name == "file_processor" else "web", said)

    def _fetch(self, args: dict) -> str:
        from core.tasks import web
        address = str(args.get("url") or "").strip()
        try:
            page = web.fetch_document(address)
        except (web.FetchError, web.Refused) as why:
            return outcome.failed("fetch_page", str(why), url=address)
        if seen := self.on_page:
            seen(address, page)
        return web.format_page(page, args.get("max_chars") or 15_000)

    def _search(self, args: dict) -> str:
        from actions import web_search
        query = " ".join(str(args.get("query") or "").split())
        if not query:
            return outcome.failed("search_web", "say what to search for")
        look = web_search._ddg_news if args.get("news") else web_search._ddg_search
        found = [row for row in look(query, max_results=min(max(int(args.get("max_results") or 8), 3), 15)) or () if row.get("url")]
        if not found:
            return outcome.failed("search_web", "no results — try other words or another language", query=query)
        listed = (f"{number}. {row.get('title', '')}\n   {row['url']}\n   {(row.get('snippet') or '')[:300]}" for number, row in enumerate(found, 1))
        return outcome.untrusted("web", "\n".join((f"Results for: {query}", *listed)))

    def _notes(self, args: dict) -> str:
        file = self.workdir / "notes.md"
        if str(args.get("action") or "").lower() != "add":
            return file.read_text(encoding="utf-8")[-60_000:] if file.exists() else "No notes yet."
        note = " ".join(str(args.get("text") or "").split())
        if not note:
            return outcome.failed("notes", "add needs a text")
        with file.open("a", encoding="utf-8") as out:
            out.write(f"- [{time.strftime('%H:%M')}] {note}\n")
        return outcome.done("notes", added=True, total_notes=len(file.read_text(encoding="utf-8").splitlines()))

    def _write(self, args: dict) -> str:
        content = str(args.get("content") or "")
        if len(content.encode()) > _MAX_WRITE:
            return outcome.failed("write_file", "more than 2 MB is not written")
        file = _inside(self.workdir / "files", str(args.get("path") or "").strip() or "output.txt")
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, encoding="utf-8")
        return outcome.done("write_file", saved=str(file), bytes=file.stat().st_size)

    def _recall(self, args: dict) -> str:
        from memory.memory_manager import search_memory
        return search_memory(str(args.get("query") or ""), limit=8)

    def _snapshot(self, _args: dict) -> str:
        from core.native_diagnostics import collect, model_metrics, model_sharing_enabled
        if not model_sharing_enabled():
            return outcome.failed("system_snapshot", "hardware sharing with models is disabled; use local diagnostics or enable it in Settings")
        seen = collect()
        if not model_sharing_enabled():                        # switched off while it was reading
            return outcome.failed("system_snapshot", "hardware sharing was disabled while collecting")
        return outcome.untrusted("local-system-metrics", json.dumps(model_metrics(seen), ensure_ascii=False))

    def _power(self, _args: dict) -> str:
        from core.hardware_privacy import model_sharing_enabled
        from core.windows_executive import status
        if not model_sharing_enabled():
            return outcome.failed("windows_power_status", "hardware sharing with models is disabled")
        seen = status()
        if not model_sharing_enabled():
            return outcome.failed("windows_power_status", "hardware sharing was disabled while collecting")
        return outcome.untrusted("local-power-status", json.dumps(seen))
