"""Every panel, page, card and window of FRIDAY opens and closes every way a person tries."""
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class InterfaceTour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        cls.home = tempfile.TemporaryDirectory()
        # Web pages (Dünya, prototype) are opened without their web view here: a
        # QWebEngine page left behind by a test crashes the whole test process at exit, and those
        # pages have their own lifecycle tests. Opening and closing them is what is tried here.
        import gui.prototype_panel as prototype_panel
        cls.patches = [patch.dict(os.environ, {"HOME": cls.home.name, "USERPROFILE": cls.home.name}),
                       patch("webbrowser.open", return_value=True),
                       patch.object(prototype_panel, "QWebEngineView", None),
                       patch.dict(sys.modules, {"PyQt6.QtWebEngineWidgets": None})]
        for p in cls.patches:
            p.start()
        from gui.window import MainWindow
        from gui import ui_tour
        cls.tour = ui_tour
        cls.w = MainWindow("")
        cls.w._close_setup()
        cls.w._ready = True
        cls.w.resize(1600, 1000)
        cls.w.show()
        ui_tour.pump(0.3)

    @classmethod
    def tearDownClass(cls):
        cls.w.close()
        cls.w.deleteLater()
        cls.tour.pump(0.2)
        for p in cls.patches:
            p.stop()
        cls.home.cleanup()

    def test_everything_opens_and_closes_every_way(self):
        with patch.object(self.tour, "STEP", 0.25):
            rows = self.tour.run(self.w)
        self.assertGreaterEqual(len(rows), 29)          # 36 before the workspace (and its 6 entries) was removed
        bad = [f"{r['title']}: {r['detail']}" for r in rows if r["status"] != "ok"]
        self.assertEqual(bad, [], "\n".join(bad))
        self.assertIs(self.w._hud_cam_stack.currentWidget(), self.w.hud)
        self.assertEqual(self.w.open_things(), [])

    def test_escape_while_friday_speaks(self):
        """21.12.2026: the audit's voice test made FRIDAY speak during the tour; Esc (rightly) silenced her and
        19 panels looked as if Esc could not close them. The tour now waits, or presses twice like a person."""
        w = self.w
        self.tour.ESC_NOTES.clear()
        base = self.tour.snapshot(w)
        w._content_sig.emit("Deneme", "metin")
        self.tour.pump(0.3)
        self.assertTrue(w.open_things())
        stopped = []
        with patch.object(w, "_do_interrupt", side_effect=lambda: (stopped.append(1),
                                                                   setattr(w, "_conversation_state", "LISTENING"))):
            w._conversation_state = "SPEAKING"
            with patch.object(self.tour, "_speaking", side_effect=lambda win: win._conversation_state == "SPEAKING"), \
                    patch.object(self.tour, "pump", side_effect=lambda t=0: self.app.processEvents()):
                self.tour._press_escape(w, base)
        self.tour.pump(0.3)
        self.assertEqual(stopped, [1])                  # the first Esc silenced her …
        self.assertEqual(w.open_things(), [])           # … the second closed the panel
        self.assertTrue(self.tour.ESC_NOTES)
        w._conversation_state = ""

    def test_home_closes_everything_at_once(self):
        w = self.w
        w._chess_sig.emit(True)
        w._content_sig.emit("Deneme", "metin")
        w._open_memory_panel()
        w._chat_btn.click()
        self.tour.pump(0.3)
        self.assertGreaterEqual(len(w.open_things()), 3)
        w._rose_home_btn.click()
        self.tour.pump(0.3)
        self.assertEqual(w.open_things(), [])
        self.assertIs(w._hud_cam_stack.currentWidget(), w.hud)

    def test_escape_cancels_a_confirmation_and_never_approves(self):
        from core import confirm
        w = self.w
        with patch.object(confirm, "resolve") as resolve:
            w._confirm_sig.emit("Kapat", "Bilgisayar kapanacak", "tok")
            self.tour.pump(0.2)
            w._escape()
            self.tour.pump(0.2)
        resolve.assert_called_once_with(False, "tok")

    def test_escape_while_speaking_only_interrupts(self):
        w = self.w
        w._chess_sig.emit(True)
        self.tour.pump(0.2)
        stops = []
        with patch.object(w, "on_interrupt", lambda: stops.append(1), create=True):
            w._conversation_state = "SPEAKING"
            w._escape()
            w._conversation_state = "LISTENING"
        self.tour.pump(0.1)
        self.assertEqual(stops, [1])
        self.assertEqual([n for n, _c in w.open_things()][:1], ["ChessPanel"])
        w.close_all()

    def test_audit_page_runs_the_tour_and_comes_back(self):
        from core import system_audit
        w = self.w
        w._open_audit_page(run=False)
        page = w._audit_page
        box, done = {}, threading.Event()
        with patch.object(self.tour, "STEP", 0.2), \
                patch.object(self.tour, "entries", lambda win, include_audit=True: [
                    ("Satranç", lambda: win._chess_sig.emit(True), None, True)]):
            page._run_ui_tour(box, done)
        self.assertTrue(done.is_set())
        self.assertEqual([(r["group"], r["status"]) for r in box["rows"]], [(system_audit.G_UI, "ok")])
        self.assertIs(w._hud_cam_stack.currentWidget(), page)
        self.assertIn((system_audit.G_UI, "Satranç"), page._rows)
        self.assertEqual(system_audit.area_of(box["rows"][0]), "Arayüz ve HUD")
        w.close_all()


if __name__ == "__main__":
    unittest.main()


class CloseButtonChoice(unittest.TestCase):
    """The tour presses only buttons that close — never one that deletes (a memory row's ✕ once did)."""

    def test_destructive_buttons_are_never_pressed_and_words_win(self):
        from PyQt6.QtWidgets import QApplication, QPushButton
        from gui import ui_tour
        self.app = QApplication.instance() or QApplication([])      # kept: without a reference it is gone at once
        row = QPushButton("✕")
        row.setToolTip("Bunu unut")
        flagged = QPushButton("✕")
        flagged.setProperty("destructive", True)
        sil = QPushButton("SİL")
        bare = QPushButton("✕")
        word = QPushButton("KAPAT")
        self.assertEqual(ui_tour._close_score(row), 0)
        self.assertEqual(ui_tour._close_score(flagged), 0)
        self.assertEqual(ui_tour._close_score(sil), 0)
        self.assertGreater(ui_tour._close_score(word), ui_tour._close_score(bare))
        self.assertGreater(ui_tour._close_score(bare), 0)
