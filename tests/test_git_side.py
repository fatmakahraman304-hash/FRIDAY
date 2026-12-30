"""Kod Ajanı's git screen: a button pressed before git has answered says so. (It raised KeyError 'branch'; the audit's own trial found it on Windows.)"""
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class NotReadYet(unittest.TestCase):
    def test_send_before_the_repository_is_read(self):
        from PyQt6.QtWidgets import QApplication, QMessageBox
        from code_chat.git_side import GitSide
        app = QApplication.instance() or QApplication([])
        view = mock.MagicMock()
        side = GitSide(view)
        with mock.patch.object(QMessageBox, "question") as asked:
            side._send()
            side._commit()
        asked.assert_not_called()
        self.assertIn("daha okunuyor", view.tell.call_args_list[0].args[0])
        side.deleteLater()
        app.processEvents()


if __name__ == "__main__":
    unittest.main()
