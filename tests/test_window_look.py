"""The window as the user meets it: the buttons, a page beside the core, the settings, the choice of a core, the opening."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QAbstractButton, QApplication

from core import look
from gui import theme
from gui.ui_tour import pump

APP = QApplication.instance() or QApplication([])


class WindowLook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from gui.window import MainWindow
        from memory import config_manager as cm
        cls.home = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.home.cleanup)
        folder = Path(cls.home.name)
        for name, value in (("CONFIG_DIR", folder), ("CONFIG_FILE", folder / "api_keys.json")):
            patch = mock.patch.object(cm, name, value)
            patch.start()
            cls.addClassCleanup(patch.stop)
        for target in ("core.wake_word.is_ready",):
            patch = mock.patch(target, return_value=False)
            patch.start()
            cls.addClassCleanup(patch.stop)
        with mock.patch.object(MainWindow, "_check_config", lambda self: True):
            w = cls.w = MainWindow("")
        cls.addClassCleanup(theme.wear_core, look.DEFAULT)
        cls.addClassCleanup(w.deleteLater)
        cls.addClassCleanup(w.close)
        w.resize(1440, 860)
        w.show()
        pump(.2)

    def setUp(self):
        self.w.resize(1440, 860)
        self.w.close_all()
        self.w._apply_state("LISTENING")
        pump(.05)

    def test_a_page_stands_beside_the_core_and_the_core_leads_home(self):
        w = self.w
        self.assertFalse(w._side_core.isVisible())
        self.assertFalse(w._rose_home_btn.isVisible())
        w._rose_settings_btn.click()
        pump(.05)
        page = w._settings_page
        self.assertTrue(page.isVisible() and w._side_core.isVisible() and w._rose_home_btn.isVisible())
        self.assertTrue(w._rose_settings_btn.isChecked())
        left = page.mapTo(w.centralWidget(), page.rect().topLeft()).x()
        self.assertGreater(left, w._side_core.geometry().right())
        QTest.mouseClick(w._side_core, Qt.MouseButton.LeftButton)
        pump(.05)
        self.assertIs(w._hud_cam_stack.currentWidget(), w.hud)
        self.assertFalse(w._side_core.isVisible() or w._rose_settings_btn.isChecked())

    def test_a_narrow_window_gives_the_page_everything(self):
        w = self.w
        w.resize(900, 640)
        w._open_settings_page()
        pump(.05)
        self.assertFalse(w._side_core.isVisible())
        for b in (*w._dock_buttons, w._mute_btn):
            at = b.mapTo(w.centralWidget(), b.rect().topLeft())
            self.assertTrue(at.x() >= 0 and at.x() + b.width() <= w.centralWidget().width(), b.toolTip())

    def test_every_button_says_what_it_is(self):
        for b in (*self.w._dock_buttons, self.w._mute_btn, self.w._swap_btn, self.w._rose_home_btn):
            self.assertTrue(b.toolTip(), b._kind)

    def test_choosing_a_core_changes_everything_and_is_kept(self):
        from memory import config_manager as cm
        w = self.w
        w._open_settings_page()
        page = w._settings_page
        page.show_category("Görünüm")
        for tile in page.core_tiles:
            tile.click()
            pump(.05)
            self.assertEqual(cm.get_core_style(), tile.kind)
            self.assertEqual(theme.C.PRI, look.WINDOW[tile.kind]["PRI"])
            self.assertEqual(w.hud._reactor.kind, tile.kind)
            self.assertIn(look.WINDOW[tile.kind]["PRI"].lower(), page.styleSheet().lower())
            self.assertEqual([t.kind for t in page.core_tiles if t.isChecked()], [tile.kind])
            shot = w.grab().toImage()
            corner = shot.pixelColor(shot.width() - 60, shot.height() - 60)
            self.assertLess(corner.lightness(), 60)
        page.core_tiles[0].click()

    def test_the_settings_open_every_panel(self):
        w = self.w
        w._open_settings_page()
        names = {b.accessibleName() for b in w._settings_page.findChildren(QAbstractButton)}
        for name in ("Konuşmalar", "Çizimler", "Sistem kartı", "Kontrol Merkezi", "Kod Ajanı", "Kod Ajanı ayarları", "Dünya", "Dünya Haritası",
                     "Holo masa", "AR ekranı", "Skydive", "Satranç", "Tartışma odası", "Kamera", "Kamera ile tara", "Yetenekler ve arşiv",
                     "Sistem denetimi", "Ses cihazları", "Motor ve sağlayıcılar", "Eklentiler", "Eklenti ayarları", "Uzaktan kontrol",
                     "Masaüstü kısayolu", "İlk kurulum", "Nerede kaldık", "Açılışı yeniden izle"):
            self.assertIn(name, names)
        by_name = {b.accessibleName(): b for b in w._settings_page.findChildren(QAbstractButton)}
        for name, seen in (("Sistem kartı", lambda: w._left_panel.isVisible()), ("Çizimler", lambda: w._page_open("_drawings")),
                           ("Kontrol Merkezi", lambda: w._page_open("_control_center")), ("Satranç", lambda: w._page_open("_chess_panel")),
                           ("Kod Ajanı ayarları", lambda: w._code_chat.page is not None)):
            by_name[name].click()
            pump(.05)
            self.assertTrue(seen(), name)
            w.close_all()
            w._open_settings_page()

    def test_typing_on_the_home_screen_begins_a_conversation(self):
        w = self.w
        w._input.clear()
        QTest.keyClicks(w, "m")
        self.assertTrue(w._right_panel.isVisible())
        self.assertEqual(w._input.text(), "m")
        w._input.clear()

    def test_the_microphone_stops_her_while_she_speaks(self):
        w, stopped = self.w, []
        w.on_interrupt = lambda: stopped.append(1)
        self.addCleanup(setattr, w, "on_interrupt", None)
        w._apply_state("SPEAKING")
        self.assertEqual(w._mute_btn._kind, "stop")
        w._mute_btn.click()
        self.assertEqual(stopped, [1])
        self.assertFalse(w._muted)
        w._apply_state("LISTENING")
        self.assertEqual(w._mute_btn._kind, "mic")
        w._mute_btn.click()
        self.assertTrue(w._muted)
        w._mute_btn.click()

    def test_the_opening_hides_the_buttons_and_gives_them_back(self):
        w = self.w
        for end in (lambda: QTest.keyClick(w, Qt.Key.Key_Space), lambda: w._apply_state("SPEAKING"), w._open_settings_page):
            w._play_opening()
            self.assertTrue(w.hud.opening() and not w._dock.isVisible() and not w._header_box.isVisible())
            end()
            pump(.05)
            self.assertFalse(w.hud.opening())
            self.assertTrue(w._dock.isVisible() and w._header_box.isVisible())
            w._apply_state("LISTENING")
            w.close_all()

    def test_hologram_and_back(self):
        from memory import config_manager as cm
        w = self.w
        first = cm.get_hud_style()
        w._swap_btn.click()
        self.assertNotEqual(cm.get_hud_style(), first)
        self.assertEqual(w.hud.hud_style, cm.get_hud_style())
        w._swap_btn.click()
        self.assertEqual(cm.get_hud_style(), first)


class Drawings(unittest.TestCase):
    def test_projects_show_their_latest_sheets(self):
        from gui.drawings_page import DrawingsPage, sheets
        from plugins import architect
        with tempfile.TemporaryDirectory() as home, mock.patch.object(architect, "ROOT", Path(home)):
            page = DrawingsPage()
            self.addCleanup(page.close)
            page.resize(1000, 640)
            page.show()
            page.refresh()
            self.assertTrue(page.empty.isVisible())
            for stamp, name in (("20261201-1000", "villa"), ("20261220-1130", "ofis")):
                folder = Path(home) / f"{stamp}-{name}"
                (folder / "07_Sunum").mkdir(parents=True)
                (folder / "plan.json").write_text(json.dumps({"name": f"{name} projesi"}), encoding="utf-8")
                os.utime(folder / "plan.json", (int(stamp[4:8]), int(stamp[4:8])))
                for version in (1, 2):
                    for k, sheet in enumerate(("zemin-kat", "kesit"), 1):
                        img = QImage(300, 200, QImage.Format.Format_RGB32)
                        img.fill(QColor("#ffffff"))
                        img.save(str(folder / "07_Sunum" / f"{name}_20261220_v{version:02d}_{k:02d}-{sheet}.png"))
                (folder / "07_Sunum" / "set.pdf").write_bytes(b"%PDF")
            page.refresh()
            self.assertFalse(page.empty.isVisible())
            self.assertEqual([page.projects.item(i).text() for i in range(2)], ["Ofis projesi\n20.12.2026", "Villa projesi\n01.12.2026"])
            self.assertEqual(page.strip.count(), 2)
            self.assertTrue(all("_v02_" in p.name for p in sheets(page.folder)))
            self.assertEqual(page.strip.item(0).toolTip(), "Zemin kat")
            self.assertTrue(page.openers["PDF paftası"].isVisible())
            self.assertFalse(page.openers["Revit"].isVisible())
            asked = []
            page.wanted.connect(asked.append)
            page.change_btn.click()
            self.assertEqual(asked, ["Ofis projesi projesinde şunu değiştir: "])


if __name__ == "__main__":
    unittest.main()
