"""Kod Ajanı's settings: an answer that comes after the section was opened anew does not touch the rows that are gone.
(It raised "wrapped C/C++ object has been deleted"; the audit's own trial found it on Windows, where the GitHub program is installed.)"""
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class LateAnswers(unittest.TestCase):
    def test_the_github_section_opened_twice(self):
        from PyQt6.QtWidgets import QApplication, QLabel
        from code_chat import github
        from code_chat.view import CodeChatView
        from gui import ui_tour
        app = QApplication.instance() or QApplication([])
        go, asked = threading.Event(), []

        def state():
            asked.append(1)
            go.wait(10)
            return {"gh": True, "git": True, "user": "deneme", "why": ""}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d, mock.patch.object(github, "state", state), mock.patch.object(github, "identity", lambda: ("A", "a@b.c")), \
                mock.patch.object(github, "repos", lambda: [{"name": "deneme/ev", "private": True, "about": "", "updated": ""}]), ui_tour._Errors() as caught:
            view = CodeChatView(store=Path(d) / "sohbetler", brains=lambda: [], inside=True)
            view.show_settings("github")
            view.page.show_section("github")
            go.set()
            end = time.monotonic() + 15
            while time.monotonic() < end and not (getattr(view.page, "repo_box", None) and view.page.repo_box.count()):
                app.processEvents()
                time.sleep(0.01)
            ui_tour.pump(0.3)
            self.assertEqual(len(asked), 2)
            names = [x.text() for x in view.page.findChildren(QLabel) if x.isVisibleTo(view.page)]
            self.assertEqual(names.count("GitHub hesabı"), 1)       # drawn once, not once for each answer
            view.shutdown()
            view.close()
            view.deleteLater()
            ui_tour.pump(0.1)
        self.assertEqual(caught.items, [])


if __name__ == "__main__":
    unittest.main()
