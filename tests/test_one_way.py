"""The same thing is done in one way, whoever asks for it (AGENTS.md)."""
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import chrome_bridge, open_page, statefile, youtube_find

ROOT = Path(__file__).resolve().parent.parent


class OneWay(unittest.TestCase):
    def test_a_page_opens_in_the_owners_chrome_and_edge_is_never_asked_first(self):
        with mock.patch.object(chrome_bridge, "chrome_exe", return_value="chrome.exe"), mock.patch.object(open_page.subprocess, "Popen") as start, \
                mock.patch("webbrowser.open") as system:
            with mock.patch.object(chrome_bridge, "show_page", return_value={"url": "x"}):
                self.assertTrue(open_page.page("https://a.test"))
            start.assert_not_called()
            with mock.patch.object(chrome_bridge, "show_page", return_value=None):
                self.assertTrue(open_page.page("https://a.test"))
            self.assertEqual(start.call_args.args[0], ["chrome.exe", "https://a.test"])
            system.assert_not_called()
            self.assertFalse(open_page.page("file:///etc/passwd"))

    def test_nothing_goes_around_the_shared_ways(self):
        found = []
        for folder in ("actions", "core", "gui", "plugins"):
            for path in (ROOT / folder).rglob("*.py"):
                name, text = path.relative_to(ROOT).as_posix(), path.read_text(encoding="utf-8")
                if "webbrowser.open(" in text and name != "core/open_page.py":
                    found.append(f"{name}: webbrowser.open → core/open_page.py")
                if re.search(r"\"shutdown\", \"/", text) and name != "core/this_pc.py" and not name.startswith("core/trials/"):
                    found.append(f"{name}: shutdown → core/this_pc.py")
                if "ytsearch" in text and name != "core/youtube_find.py":
                    found.append(f"{name}: ytsearch → core/youtube_find.py")
                if re.search(r"launch_persistent_context|connect_over_cdp|remote-debugging-port|headless=False", text):
                    found.append(f"{name}: başka bir Chrome → core/chrome_bridge.py (yalnız sahibinin Chrome'u)")
                if "--user-data-dir" in text and name != "core/skydive_exam.py":       # its examination, only on a machine without the owner
                    found.append(f"{name}: ayrı Chrome profili")
        self.assertEqual(found, [])

    def test_a_youtube_link_needs_no_search(self):
        self.assertEqual(youtube_find.first("https://youtu.be/dQw4w9WgXcQ")[0], "dQw4w9WgXcQ")
        self.assertEqual(youtube_find.first("dQw4w9WgXcQ")[0], "dQw4w9WgXcQ")

    def test_a_file_locked_for_a_moment_is_not_read_as_empty(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "a.json"
        path.write_text(json.dumps({"a": 1}), encoding="utf-8")
        real, left = statefile._parse, [2]

        def parse(p, kind):
            if left[0]:
                left[0] -= 1
                raise PermissionError("in use")
            return real(p, kind)
        with mock.patch.object(statefile, "_parse", parse):
            self.assertEqual(statefile.read(path, {}), {"a": 1})


if __name__ == "__main__":
    unittest.main()
