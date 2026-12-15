"""Gece Moru design and the self-check page stay wired on every surface."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class GeceMoruHud(unittest.TestCase):
    def test_shared_files_are_identical_copies(self):
        for name in ("stark.js", "reactor.js", "friday-theme.css", "denetim.html"):
            self.assertEqual((ROOT / "web" / name).read_bytes(),
                             (ROOT / "dashboard/static" / name).read_bytes(), name)

    def test_old_rose_design_is_gone(self):
        for path in ("web/rose.js", "dashboard/static/rose.js"):
            self.assertFalse((ROOT / path).exists(), path)
        for name in ("web/index.html", "dashboard/static/app.html", "web/sw.js",
                     "web/friday-theme.css", "gui/theme.py", "web/manifest.webmanifest"):
            text = (ROOT / name).read_text(encoding="utf-8").lower()
            self.assertNotIn("rose.js", text, name)
            self.assertNotIn("#ff4fa3", text, name)
            self.assertNotIn("#14091f", text, name)

    def test_shell_and_selftest_are_loaded_and_cached(self):
        self.assertIn('<script src="stark.js"></script>', (ROOT / "web/index.html").read_text(encoding="utf-8"))
        self.assertIn('<script src="/assets/stark.js"></script>', (ROOT / "dashboard/static/app.html").read_text(encoding="utf-8"))
        sw = (ROOT / "web/sw.js").read_text(encoding="utf-8")
        self.assertIn("'stark'", sw)
        self.assertIn("'denetim.html'", sw)
        server = (ROOT / "dashboard/server.py").read_text(encoding="utf-8")
        for part in ('"stark.js"', '"denetim.html"', '@app.post("/api/selftest")', "feature_checks.run_check"):
            self.assertIn(part, server)

    def test_selftest_page_covers_every_module_and_view(self):
        page = (ROOT / "web/denetim.html").read_text(encoding="utf-8")
        sw = (ROOT / "web/sw.js").read_text(encoding="utf-8")
        scripts = re.search(r"const SCRIPTS = \[([^\]]+)\]", sw).group(1)
        for name in re.findall(r"'([a-z-]+)'", scripts):
            self.assertIn(f"'{name}'", page, name)
        for kind in ("phone", "tablet", "tv", "projector", "watch"):
            self.assertIn(f"['{kind}',", page)
        self.assertIn("window.FRIDAY_SELFTEST", page)
        self.assertIn("selftest=1", page)

    def test_app_selftest_mode_never_touches_the_saved_profile(self):
        app = (ROOT / "web/app.js").read_text(encoding="utf-8")
        self.assertIn("q.get('selftest') === '1'", app)
        self.assertIn("if (!SELFTEST) localStorage.setItem('friday_web'", app)
        self.assertIn("!SELFTEST && 'serviceWorker' in navigator", app)

    def test_desktop_palette_is_gece_moru(self):
        from gui import theme
        self.assertEqual(theme.C.PRI, "#a77bff")
        self.assertEqual(theme.C.ACC, "#ff5fd2")
        self.assertEqual(theme.C.BG, "#07061a")
        self.assertIn('"gece-moru-v1"', (ROOT / "gui/window.py").read_text(encoding="utf-8"))
        self.assertNotIn("\"" + "mark" + "-hud-v1\"", (ROOT / "gui/window.py").read_text(encoding="utf-8"))
        self.assertNotIn('"rose-v2"', (ROOT / "gui/window.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
