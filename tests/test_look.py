"""One look on every surface: the shared files, the three palettes, the self-check page."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class OneLook(unittest.TestCase):
    def test_shared_files_are_identical_copies(self):
        for name in ("stark.js", "reactor.js", "friday-theme.css", "denetim.html", "face.webp", "eye.webp"):
            self.assertEqual((ROOT / "web" / name).read_bytes(),
                             (ROOT / "dashboard/static" / name).read_bytes(), name)

    def test_old_designs_are_gone(self):
        for name in ("web/index.html", "web/stark.js", "web/app.js", "dashboard/static/app.html", "dashboard/static/tv.html", "web/sw.js",
                     "web/friday-theme.css", "gui/theme.py", "gui/window.py", "web/manifest.webmanifest", "web/icon.svg"):
            text = (ROOT / name).read_text(encoding="utf-8").lower()
            for old in ("rose.js", "#ff4fa3", "#14091f", "#35d4ff", "53,212,255", "arc-mavi", "gece-moru"):
                self.assertNotIn(old, text, name)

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
        self.assertIn("if (!SELFTEST) Kept.put('friday_web'", app)
        self.assertIn("!SELFTEST && 'serviceWorker' in navigator", app)

    def test_the_pages_wear_the_windows_colours(self):
        from core import look
        css = (ROOT / "web/friday-theme.css").read_text(encoding="utf-8")
        blocks = {"kor": css[css.index(":root{"):], "buz": css[css.index(":root[data-core=buz]"):], "mor": css[css.index(":root[data-core=mor]"):]}
        for kind, text in blocks.items():
            text, own = text[:text.index("}")], look.WINDOW[kind]
            for var, name in (("bg", "BG"), ("pri", "PRI"), ("acc", "ACC"), ("text", "TEXT"), ("red", "RED")):
                self.assertIn(f"--{var}:{own[name]};", text, (kind, var))

    def test_choosing_a_core_recolours_what_is_already_open(self):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication, QLabel

        from core import look
        from gui import theme
        app = QApplication.instance() or QApplication([])
        self.assertIsNotNone(app)
        self.addCleanup(theme.wear_core, look.DEFAULT)
        label = QLabel("x")
        for start in look.NAMES:
            for want in look.NAMES:
                theme.wear_core(start)
                label.setStyleSheet(";".join(f"{k}:{v}" for k, v in theme.current_palette().items()))
                old = theme.current_palette()
                theme.wear_core(want)
                theme.retheme_all_widgets(old, theme.current_palette())
                got = dict(part.split(":") for part in label.styleSheet().split(";"))
                same = {v: k for k, v in look.WINDOW[start].items()}
                for k, v in got.items():
                    if same[look.WINDOW[start][k]] == k:              # two names may share one colour
                        self.assertEqual(v.lower(), look.WINDOW[want][k].lower(), (start, want, k))

    def test_words_can_be_read_in_every_look(self):
        from core import look

        def light(c):
            v = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
            return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]

        def contrast(a, b):
            hi, lo = sorted((light(a), light(b)), reverse=True)
            return (hi + .05) / (lo + .05)
        for kind, c in look.WINDOW.items():
            for ground in ("BG", "PANEL", "PANEL2", "DARK"):
                for ink in ("TEXT", "TEXT_MED", "TEXT_DIM", "PRI"):
                    self.assertGreater(contrast(c[ink], c[ground]), 4.5, (kind, ink, ground))
            self.assertGreater(contrast(c["DARK"], c["PRI"]), 4.5, kind)        # the words on a lit button


if __name__ == "__main__":
    unittest.main()
