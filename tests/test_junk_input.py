"""Nonsense from a model or a microphone — wrong types, huge text, not-a-number, paths that are none — gets a plain answer from every tool
that works on this computer alone: no crash, no empty answer, no raw Python error read out to the user."""
import importlib
import json
import random
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import dictation, hold
from core.trials import _kit

TOOLS = ["habits", "sources", "flashcards", "file_tidy", "folder_backup", "presentation", "pdf_tools", "my_documents", "page_watch", "mcp_servers", "ifc_model", "doc_compare", "timers", "special_days", "calendar_days", "work_plan", "expenses", "site_tools", "survey", "deadlines", "todo_list",
         "site_diary", "project_memory", "capacity_simulation", "studio_utilities", "thinking_studio", "chess", "search_history", "care_notes", "quiet_mode",
         "learned_rules", "core_modes", "screen_time", "day_report", "work_status"]
JUNK = ["", None, " ", "x" * 5000, "🏠\u202e\x00", "'; DROP TABLE", 0, -1, 1e308, "nan", "inf", "-0", True, [], ["a"], {"a": 1}, "2026-02-30", "../../etc/passwd",
        "bozuk.ifc", "bos.pdf", "a.txt", "b.docx", "%s%n", "[]", "{}", "{", "hepsi", "12,500", "31.02"]
RAW = re.compile(r"Traceback|has no attribute|could not convert|unsupported operand|invalid literal|index out of range|NoneType|not subscriptable|\[Errno|"
                 r"KeyError|must be (a |an )?(str|string|real|int)|not iterable|codec can't|cannot unpack|unhashable|not supported between|broke off halfway|embedded null|"
                 r"cannot convert float|out of range|bad operand|not all arguments")


def actions(props: dict) -> list:
    words = re.sub(r"\(.*?\)", "", (props.get("action") or {}).get("description", "").split(".")[0]).split("|")
    return [w.strip() for w in words if re.fullmatch(r"[a-z_]+", w.strip())] + ["yok_boyle", "", None]


class Junk(unittest.TestCase):
    maxDiff = None
    ROUNDS = 12

    def test_every_tool_answers_in_words(self):
        rng, bad, n = random.Random(20261223), {}, 0
        _acts, plugs = _kit.registry()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            box = Path(d)
            for name in ("flashcards", "sources", "habit_log", "folder_backup"):          # what these keep, kept here for the while
                p = patch(f"core.{name}._path", lambda n=name: box / f"{n}.json")
                p.start()
                self.addCleanup(p.stop)
            (box / "bozuk.ifc").write_bytes(b"ISO-10303-21;\nDATA;#1=IFCWALL('a',$,'x');#2=IFCRELAGGREGATES();#3=IFCLOCALPLACEMENT(#3,#3);#4=IFCDOOR(#9);"
                                            b"#5=IFCUNITASSIGNMENT((#77));#6=IFCBUILDINGSTOREY('s');ENDSEC;END-ISO-10303-21;")
            (box / "bos.pdf").write_bytes(b"")
            (box / "a.txt").write_text("Bir cümle.", encoding="utf-8")
            (box / "b.docx").write_bytes(b"PK\x03\x04")
            from core import expenses, timers
            with _kit.approve(False), patch("core.open_data._get", side_effect=OSError("ağ yok")), patch("core.tasks.web.fetch_document", side_effect=RuntimeError("ağ yok")), patch("plugins.file_to_device.roots", lambda: [box]), \
                    patch("actions.file_controller._get_documents", lambda: box), patch.object(expenses, "_path", lambda: box / "g.json"), \
                    patch.object(timers, "_path", lambda: box / "t.json"), patch("memory.memory_manager.MEMORY_PATH", box / "m.json"), \
                    patch("memory.memory_manager.BACKUP_PATH", box / "m.json.bak"), patch("memory.memory_manager.ARCHIVE_PATH", box / "arsiv.json"), \
                    patch("core.library.path", lambda: box / "d.db"), patch("core.library.start_refresh", lambda *_a, **_k: False), \
                    patch("core.page_watch._path", lambda: box / "p.json"), patch("core.mcp_client._path", lambda: box / "mcp.json"), \
                    patch("core.gemini.client", side_effect=RuntimeError("model yok"), create=True):
                for name in TOOLS:
                    props = importlib.import_module("plugins." + name).PLUGIN["parameters"]["properties"]
                    for action in actions(props):
                        for _ in range(self.ROUNDS):
                            p = {"action": action, **{k: rng.choice(JUNK) for k in props if k != "action" and rng.random() < .6}}
                            n += 1
                            said = str(plugs.run(name, p, player=_kit.Screen()))
                            if not said.strip() or said.startswith("error:") or RAW.search(said):
                                bad.setdefault((name, action, re.sub(r"\d+", "#", said)[:90]), json.dumps(p, ensure_ascii=False, default=str)[:200])
        self.assertGreater(n, 800)
        self.assertEqual({f"{t}/{a}: {s}": p for (t, a, s), p in bad.items()}, {})
        self.assertFalse(dictation.on() or hold.on())


if __name__ == "__main__":
    unittest.main()
