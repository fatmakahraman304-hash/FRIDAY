"""Every button on the settings page, clicked, with the outside world faked."""
import os
import types
import sys
import tempfile
import traceback
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class SettingsButtons(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def pump(self, n=20):
        for _ in range(n):
            self.app.processEvents()

    def test_all_buttons_work_without_errors(self):
        from PyQt6 import sip
        from PyQt6.QtWidgets import QAbstractButton, QDialog, QLabel, QMessageBox, QLineEdit
        from plugins import smart_home   # the same object the page imports
        errors = []
        hook = sys.excepthook
        sys.excepthook = lambda t, v, tb: errors.append("".join(traceback.format_exception(t, v, tb)))
        self.addCleanup(setattr, sys, "excepthook", hook)
        from pathlib import Path
        from memory import config_manager, memory_manager
        with tempfile.TemporaryDirectory() as home, \
             patch.object(config_manager, "CONFIG_DIR", Path(home) / "config"), \
             patch.object(config_manager, "CONFIG_FILE", Path(home) / "config" / "api_keys.json"), \
             patch.object(memory_manager, "MEMORY_PATH", Path(home) / "long_term.json"), \
             patch.object(memory_manager, "BACKUP_PATH", Path(home) / "long_term.json.bak"), \
             patch.object(memory_manager, "ARCHIVE_PATH", Path(home) / "long_term_archive.json"), \
             patch.object(memory_manager, "_LEGACY_MEMORY_PATH", Path(home) / "none.json"), \
             patch("gui.window.MainWindow._create_desktop_shortcut") as shortcut, \
             patch("gui.window.MainWindow._toggle_autostart") as autostart, \
             patch.dict(os.environ, {"HOME": home, "USERPROFILE": home}), \
             patch("webbrowser.open", return_value=True) as browser, \
             patch("core.composio.check", return_value=(True, "Anahtar geçerli")), \
             patch("core.composio.save_api_key"), \
             patch.object(smart_home, "connect", return_value=(True, "3 cihaz bulundu")), \
             patch("core.frontier.check", return_value=(True, "gpt-6-astra ✓")), \
             patch("core.frontier.save_keys") as save_frontier, \
             patch("core.friday_agent.frontier_brains", return_value=[types.SimpleNamespace(model="gpt-6-astra")]), \
             patch("core.application_learning.start", return_value="Başladı"), \
             patch("gui.window.MainWindow._toggle_wake_word"), \
             patch.object(QDialog, "exec", lambda self, *a: 0), \
             patch.object(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.No)), \
             patch.object(QMessageBox, "information", staticmethod(lambda *a, **k: 0)), \
             patch.object(QMessageBox, "warning", staticmethod(lambda *a, **k: 0)):
            # the memory page has a "forget" button on every line, and this test presses every button: a memory of its own
            memory_manager.remember("deneme kaydı", "unutulacak", "notes")
            from gui.window import MainWindow
            w = MainWindow("")

            def _dispose():
                w.close()
                w.deleteLater()
                self.pump(30)
            self.addCleanup(_dispose)
            w._close_setup()
            w._ready = True
            w.show()
            self.pump()
            w._open_settings_page()
            self.pump()
            sp = w._settings_page
            by_name = {b.accessibleName() or b.text(): b for b in sp.findChildren(QAbstractButton)}
            # The connection rows: fill in, click, and see the answer arrive.
            for edit in sp.findChildren(QLineEdit):
                if edit.accessibleName() == "Home Assistant erişim jetonu":
                    edit.setText("token")
                if edit.accessibleName() == "Uygulama adı":
                    edit.setText("CapCut")
            for label in ("Composio anahtarını dene", "Home Assistant’a bağlan", "Composio sitesini aç",
                          "Composio anahtarını kaydet", "Üst düzey zekâ anahtarlarını kaydet",
                          "Üst düzey zekâyı dene"):
                by_name[label].click()
            import time
            deadline = time.monotonic() + 3
            texts = lambda: " ".join(l.text() for l in sp.findChildren(QLabel))
            while time.monotonic() < deadline and not ("Anahtar geçerli" in texts() and "3 cihaz" in texts()
                                                        and "gpt-6-astra ✓" in texts()):
                self.pump(5)
                time.sleep(.05)
            self.assertIn("✓ Anahtar geçerli", texts())
            self.assertIn("✓ 3 cihaz bulundu", texts())
            self.assertIn("✓ gpt-6-astra ✓", texts())
            save_frontier.assert_called_with("", "")
            browser.assert_called_with("https://dashboard.composio.dev")
            # Every other button: tabs, toggles and "open" rows.
            skip = ("Kapat", "GÜNCELLE", "Test et", "Bağlan", "Anahtar al", "Kaydet")
            # Rows that open a web view (workspace, world map) have their own
            # tests; a QWebEngine page left behind here crashes the process
            # at exit.
            web_rows = ("Çalışma Merkezi", "Dünya Haritası")
            # A click may redraw a row, and its buttons are then new objects: look again after every click, until each
            # button (by its name and which one of that name it is) has been pressed once.
            pressed = set()

            def next_one():
                count = {}
                for b in sp.findChildren(QAbstractButton):
                    name = (type(b).__name__, b.accessibleName() or b.text())
                    count[name] = count.get(name, 0) + 1
                    if (name, count[name]) not in pressed:
                        pressed.add((name, count[name]))
                        return b
                return None
            while (button := next_one()) is not None:
                self.assertLess(len(pressed), 1000)
                if any(s in button.text() for s in skip) or button.accessibleName() in web_rows:
                    continue
                toggle = type(button).__name__ == "Toggle"
                button.click()
                self.pump(5)
                if toggle and not sip.isdeleted(button):
                    button.click()          # and back, so the test changes nothing
                    self.pump(5)
                if not sp.isVisible():
                    w._open_settings_page()
                    self.pump(5)
        self.assertGreater(len(pressed), 30)
        self.assertEqual(errors, [])
        self.assertTrue(shortcut.called and autostart.called)


if __name__ == "__main__":
    unittest.main()
