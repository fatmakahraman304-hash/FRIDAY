"""Holo Masa: hands, notes, camera, and what happens when the 3D picture's process ends."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import QApplication

from core.holo_desk import Hands, obj_text, parse_obj
from gui import globe_view, holo_stage
from gui.holo_desk import HoloDesk
from plugins import holo_desk as command


def hand(ident="Left", x=.4, pinch=True):
    p = np.tile([x, .5, 0.], (21, 1))
    p[5], p[17] = [x - .06, .5, 0], [x + .06, .5, 0]
    p[4], p[8] = [x, .35, 0], [x + (.01 if pinch else .09), .35, 0]
    return {"id": ident, "score": .95, "points": p.tolist()}


class Life:
    """The page's process, played: what is sent to it is kept, and it can be told to speak or to end."""
    made: list = []

    def __init__(self, say, way="card", page=""):
        self.say, self.way, self.page, self.sent, self.ended = say, way, page, [], False
        Life.made.append(self)

    def send(self, **said):
        self.sent.append(said)

    def end(self):
        self.ended = True

    def page_says(self, ev, **words):
        self.say(self, "said", {"console": "HOLO:" + json.dumps({"ev": ev, **words}), "line": 1})

    def dies(self, why="kod 0xc0000005"):
        self.say(self, "died", why)

    def calls(self, name):
        return [s["js"] for s in self.sent if s.get("js", "").startswith(f"window.holo.{name}(")]


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "notes.json"
        self.kept = [0]
        for other in self.app.allWidgets():                    # a table another test left behind must not start its page among these
            if isinstance(other, holo_stage.HoloStage):
                other.stop()
        Life.made = []
        for p in (patch.object(globe_view, "_Process", Life), patch.object(globe_view, "available", lambda: True),
                  patch("memory.config_manager.get_holo_way", lambda: self.kept[-1]), patch("memory.config_manager.save_holo_way", self.kept.append),
                  patch.object(holo_stage, "_log", lambda *_: None)):
            p.start()
            self.addCleanup(p.stop)
        self.desk = self.open()

    def open(self, **kw):
        desk = HoloDesk(**{"notes_path": self.path, **kw})
        desk.resize(1000, 700)
        desk.show()
        self.app.processEvents()

        def close():
            desk.close()
            if desk.stage is not None:
                desk.stage.stop()
            self.app.processEvents()
        self.addCleanup(close)
        return desk

    def until(self, check, seconds=3):
        end = time.monotonic() + seconds
        while not check() and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.01)
        self.assertTrue(check())

    def ready(self):
        life = Life.made[-1]
        life.page_says("ready")
        self.app.processEvents()
        return life


class Core(unittest.TestCase):
    def test_obj_rejects_invalid_indices_nan_and_resource_exhaustion(self):
        for text in ("v nan 0 0\nf 1 1 1", "v 0 0 0\nf 0 1 1", "v 0 0 0\nf 1 2 3", "x" * 2000001):
            with self.subTest(text=text[:30]), self.assertRaises(ValueError):
                parse_obj(text)
        v, f = parse_obj("mtllib https://example.invalid/never-loaded\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf -3 -2 -1")
        self.assertEqual(f.tolist(), [[0, 1, 2]])
        again, _ = parse_obj(obj_text(v, f))
        np.testing.assert_allclose(again, v, atol=1e-5)

    def test_pinch_hysteresis_tracking_loss_and_bad_landmarks(self):
        state = Hands()
        first = state.update([hand()])
        self.assertTrue(first[0]["pinch"] and first[0]["down"])
        self.assertFalse(state.update([hand()])[0]["down"])
        self.assertEqual(state.update([]), [])
        self.assertTrue(state.update([hand()])[0]["down"])
        self.assertFalse(state.update([hand(pinch=False)])[0]["pinch"])
        bad = hand()
        bad["points"][3][0] = float("nan")
        self.assertEqual(state.update([bad]), [])

    def test_tool_returns_actual_receipt_and_cannot_enable_camera(self):
        player = Mock()
        player.holo_desk_command.return_value = {"status": "done"}
        self.assertIn("[done]", command.run({"mode": "open", "camera": True}, player))
        player.holo_desk_command.assert_called_once_with({"mode": "open", "shape": "Küp"})
        self.assertIn("[failed]", command.run({"mode": "camera"}, player))
        player.holo_desk_command.return_value = {"status": "failed", "error": "broken"}
        self.assertIn("[failed]", command.run({"mode": "open"}, player))


class Table(Base):
    def test_when_a_way_of_drawing_ends_the_next_one_takes_over_and_the_model_comes_back(self):
        first = self.ready()
        self.assertEqual((first.way, first.page), ("card", "gui.holo_page"))
        told = []
        self.desk.stage.put({"kind": "plan", "title": "Motor", "key": "m"}, told.append)
        first.page_says("added", token=2, state={"items": ["Motor"]})
        self.assertFalse(told[0].get("error"))
        waiting = []
        self.desk.order({"do": "explode"}, waiting.append)
        first.dies()
        self.assertFalse(waiting[0]["ok"])                          # nobody is left waiting for an answer
        self.assertEqual(self.kept[-1], 1)
        self.until(lambda: len(Life.made) == 2)
        second = self.ready()
        self.assertEqual(second.way, "software")
        self.assertTrue(second.calls("light"))
        self.assertTrue(any('"Motor"' in c for c in second.calls("add")), second.sent)
        self.assertFalse(self.desk.empty.isVisible())

    def test_what_was_on_its_way_is_brought_by_the_next_way_and_put_once(self):
        told = []
        self.desk.stage.put({"kind": "plan", "title": "Kalp"}, told.append)       # the page is not there yet
        Life.made[-1].dies()
        self.until(lambda: len(Life.made) == 2)
        life = self.ready()
        self.assertEqual(sum('"Kalp"' in c for c in life.calls("add")), 1)
        self.assertEqual(told, [])
        life.page_says("added", token=int(life.calls("add")[-1].rstrip(")").rsplit(",", 1)[1]), state={"items": ["Kalp"]})
        self.assertEqual(len(told), 1)

    def test_after_the_last_way_it_is_said_and_can_be_tried_again(self):
        told = []
        self.desk.stage.put({"kind": "plan", "title": "Ağır model"}, told.append)
        while self.desk.stage is not None and len(Life.made) < 9:
            n = len(Life.made)
            Life.made[-1].dies("kod 0x46")
            self.until(lambda: self.desk.stage is None or len(Life.made) > n)
        self.assertEqual([m.way for m in Life.made[:3]], ["card", "software", "pictures"])
        self.assertIsNone(self.desk.stage)
        self.assertIn("çökertti", told[0]["error"])                   # the model that brings every way down is not tried for ever
        self.assertTrue(self.desk.empty.isVisible())
        self.assertIn("hiçbir yolla", self.desk.bring({"mode": "show", "query": "kalp"}))
        self.desk.again.click()
        self.assertEqual(Life.made[-1].way, "card")
        self.assertFalse(self.desk.empty.isVisible())

    def test_closed_right_after_a_crash_it_stays_closed(self):
        Life.made[-1].dies()
        self.desk.stage.stop()
        end = time.monotonic() + .7
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.01)
        self.assertEqual(len(Life.made), 1)

    def test_a_page_that_cannot_draw_moves_on_as_well(self):
        Life.made[-1].page_says("broken", text="WebGL yok")
        self.assertTrue(Life.made[0].ended)
        self.until(lambda: len(Life.made) == 2)
        self.assertEqual(Life.made[-1].way, "software")

    def test_the_way_that_held_is_used_at_the_next_start(self):
        self.kept.append(2)
        self.open()
        self.assertEqual(Life.made[-1].way, "pictures")

    def test_the_keys_go_to_the_page_and_not_to_the_shortcuts(self):
        life, stage = self.ready(), self.desk.stage
        for key, text in ((Qt.Key.Key_G, "ğ"), (Qt.Key.Key_Tab, "\t")):
            asked = QKeyEvent(QEvent.Type.ShortcutOverride, key, Qt.KeyboardModifier.NoModifier, text)
            asked.ignore()
            stage.event(asked)
            self.assertTrue(asked.isAccepted())
            QApplication.sendEvent(stage, QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, text))
            self.assertEqual(life.sent[-1]["key"][:4], [True, key.value, 0, text])

    def test_the_card_is_given_back_only_when_nobody_looks(self):
        self.ready().page_says("added", token=1, state={"items": ["Çekirdek"]})
        self.desk.stage.rest()
        self.assertFalse(Life.made[-1].ended)
        self.desk.hide()
        self.desk.stage.rest()
        self.assertTrue(Life.made[-1].ended)
        self.desk.show()
        self.assertEqual(len(Life.made), 2)
        self.assertTrue(self.ready().calls("add"))


class Page(Base):
    def test_open_show_hide_never_requests_camera(self):
        with patch("cv2.VideoCapture") as capture:
            self.desk.hide()
            self.desk.show()
            self.app.processEvents()
            capture.assert_not_called()
        self.assertFalse(self.desk.camera.isChecked())

    def test_pause_ignores_stale_frames_and_resume_waits_for_release(self):
        desk = self.desk
        rgb = np.zeros((360, 640, 3), np.uint8)

        def see(*hands):
            with desk._lock:
                desk._packet = (rgb, list(hands))
            desk._tick()
        desk.pause.click()
        see(hand())
        self.assertEqual(desk.hands, [])
        self.assertFalse(desk.camera.isChecked())
        desk.pause.click()
        see(hand())
        self.assertTrue(desk._await_release)
        self.assertEqual(desk.hands, [])
        see(hand(pinch=False))
        self.assertFalse(desk._await_release)
        self.assertFalse(desk.hands[0]["pinch"])
        see(hand())
        self.assertTrue(desk.hands[0]["pinch"])
        desk._last_packet -= 1
        desk._tick()
        self.assertEqual(desk.hands, [])                              # a camera that stopped sending holds nothing

    def test_voice_status_reports_the_real_pause_and_release_state(self):
        from gui.window import MainWindow
        owner, player = SimpleNamespace(_holo_desk=self.desk), Mock()
        self.desk.pause.click()
        for paused in (True, False):
            if not paused:
                self.desk.pause.click()
            request = {"params": {"mode": "status"}}
            MainWindow._holo_desk_command(owner, request)
            result = request["result"]
            self.assertEqual(result["hand_control_paused"], paused)
            self.assertEqual(result["awaiting_hand_release"], not paused)
            self.assertFalse(result["camera_requested"])
            player.holo_desk_command.return_value = result
            self.assertIn("duraklatıldı" if paused else "parmaklarını ayır", command.run({"mode": "status"}, player))

    def test_notes_survive_close_and_a_page_that_came_back(self):
        life = self.ready()
        life.page_says("note", text="Deniz — proje notu")
        self.app.processEvents()
        self.desk.hide()
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8"))["notes"], "Deniz — proje notu")
        self.assertEqual(self.open().notes, "Deniz — proje notu")
        self.assertIn("Deniz", self.ready().calls("note")[-1])

    def test_corrupt_note_is_retained_instead_of_overwritten(self):
        bad = self.path.with_name("broken.json")
        bad.write_text("{broken", encoding="utf-8")
        other = self.open(notes_path=bad)
        other.write_notes("yeni")
        other._save_notes()
        self.assertTrue(other.notes_locked)
        self.assertEqual(bad.read_text(encoding="utf-8"), "{broken")

    def test_camera_is_released_on_hide_with_bounded_mailbox(self):
        camera = Mock()
        camera.isOpened.return_value = True
        camera.read.return_value = (True, np.zeros((360, 640, 3), np.uint8))
        with patch("cv2.VideoCapture", return_value=camera), patch("actions.screen_processor._get_camera_index", return_value=0), \
                patch("core.holo_desk.HandTracker", side_effect=RuntimeError("test, tracking unavailable")):
            self.desk.camera.click()
            self.until(lambda: camera.read.called)
            self.desk.hide()
            self.desk._thread.join(3)
            self.assertFalse(self.desk._thread.is_alive())
        camera.release.assert_called_once()
        self.assertIsNone(self.desk._packet)
        self.assertFalse(self.desk.camera.isChecked())


if __name__ == "__main__":
    unittest.main()
