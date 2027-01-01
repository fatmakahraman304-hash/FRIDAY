"""Who works on a background task: a role, its tools and its budget, each written in a Markdown file under agents/.

    ---
    name: editor
    description: what it is for, in a line
    title: Düzeltmen
    tools: notes, write_file
    rounds: 60
    minutes: 10
    ---
    What it should do, in plain words.

With `mode: research` it works by the method of core/tasks/research.py, otherwise freely until it is done. A file with a mistake is named in the log
and left out; the others still load.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

MODES = ("", "agent", "research")          # what may stand behind "mode:"


@dataclass
class AgentProfile:
    """A role as its file tells it. `minutes` and `rounds` are its budget when the one who starts it names none."""
    name: str
    title: str = ""
    description: str = ""
    tools: "list[str] | tuple" = ()
    minutes: int = 10
    rounds: int = 40
    instructions: str = ""
    file: str = ""                             # where it was read, for the log
    mode: str = ""


FALLBACK = AgentProfile("general", "General", "Any longer piece of work.", ["search_web", "fetch_page", "notes", "write_file"],
                        instructions="Bring the task to its end with your tools, then write a clear result.")      # when there is no usable file


def parse(text: str, file: str = "") -> AgentProfile:
    """The profile in this text; ValueError says what is wrong with it."""
    split = re.fullmatch(r"\ufeff?\s*---[ \t]*\n(.*?)\n---[ \t]*(?:\n(.*))?", text, re.S)
    if split is None:
        raise ValueError("a profile begins with a --- block")
    said: dict[str, str] = {}
    for line in filter(None, map(str.strip, split[1].splitlines())):
        if line.startswith("#"):
            continue
        key, colon, value = line.partition(":")
        if not colon:
            raise ValueError(f"header line is not 'key: value': {line!r}")
        said[key.strip().lower()] = value.strip()

    def number(key: str, usual: int, most: int) -> int:
        try:
            return min(max(int(said.get(key, usual)), 1), most)
        except ValueError:
            raise ValueError(f"{key} must be a whole number") from None
    name, mode, tools, orders = said.get("name", "").lower(), said.get("mode", "").lower(), re.findall(r"[^,\s]+", said.get("tools", "")), (split[2] or "").strip()
    for fine, why in ((re.fullmatch(r"[a-z][a-z0-9_-]{1,31}", name), "name must be 2-32 lowercase letters, digits, - or _"),
                      (tools, "tools is empty — an agent with no tools can only guess"), (orders, "no instructions under the header"),
                      (mode in MODES, "mode must be one of: " + ", ".join(filter(None, MODES)))):
        if not fine:
            raise ValueError(why)
    return AgentProfile(name, said.get("title") or name.title(), said.get("description", ""), tools, number("minutes", 10, 720), number("rounds", 40, 1000),
                        orders, file, mode.replace("agent", ""))


def load(dirs, log=print) -> dict[str, AgentProfile]:
    """{name: profile} from these folders; of two with one name the later folder's counts."""
    found: dict[str, AgentProfile] = {}
    for file in (file for folder in dirs for file in sorted(Path(folder).glob("*.md"))):
        if file.name[0] in "_." or file.stem.lower() == "readme":
            continue
        try:
            profile = parse(file.read_text(encoding="utf-8"), file.name)
            found[profile.name] = profile
        except (OSError, ValueError) as exc:
            log(f"[Tasks] {file.name} okunamadı, atlandı: {exc}")
    return found or {FALLBACK.name: FALLBACK}
