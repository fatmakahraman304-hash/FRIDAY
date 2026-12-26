"""FRIDAY's face: the artwork is whole, and the voice, the lids and the gaze move it."""
import os
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PyQt6.QtCore import QRect
from PyQt6.QtGui import QColor, QImage, QPainter
from PyQt6.QtWidgets import QApplication

from core import friday_face
from core.avatar import HoloAvatar
from core.friday_face import Art, Face, mouth_mix

ROOT = Path(__file__).resolve().parents[1]
W = 480


class FridayFace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.art = Art.get("buz", wait=True)

    def picture(self, **pose):
        image = QImage(W, W, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(QColor("#020a15"))
        face = Face()
        face._shown_at = 0.0                           # she has been there for a while
        p = QPainter(image)
        face.paint(p, W / 2, W / 2, W, kind="buz", t=9.0, **pose)
        p.end()
        return np.array(image.constBits().asarray(image.sizeInBytes()), dtype=np.int16).reshape(W, W, 4)[..., :3]

    def changed_rows(self, a, b):
        rows = np.flatnonzero((np.abs(a - b).max(2) > 12).any(1))
        self.assertGreater(len(rows), 3)
        return rows.min() / W, rows.max() / W

    def test_artwork_is_shipped_whole(self):
        self.assertIsNotNone(self.art, Art._error)
        self.assertLess(sum(f.stat().st_size for f in friday_face.ART.iterdir()), 400 * 1024)
        for region in ("mouth", "lids"):
            self.assertTrue(self.art.frame.contains(QRect(*self.art.meta[region])))

    def test_talking_moves_only_the_lower_face_and_blinking_only_the_eyes(self):
        rest = self.picture()
        top, _ = self.changed_rows(rest, self.picture(mouth=1.0))
        self.assertGreater(top, 0.42)
        top, bottom = self.changed_rows(rest, self.picture(open_=0.0))
        self.assertGreater(top, 0.24)
        self.assertLess(bottom, 0.48)
        self.changed_rows(rest, self.picture(gaze=(1.0, 0.0)))

    def test_every_mouth_shape_is_a_different_picture(self):
        shapes = [self.picture(mouth=0.8, wide=w) for w in (-1.0, 0.0, 1.0)]
        for a, b in ((0, 1), (1, 2), (0, 2)):
            self.changed_rows(shapes[a], shapes[b])

    def test_mixes_always_add_up_to_one_whole_face(self):
        for mouth in np.linspace(-0.2, 1.2, 23):
            for wide in np.linspace(-1.3, 1.3, 9):
                self.assertAlmostEqual(sum(a for *_, a in mouth_mix(mouth, wide)), 1.0)

    def test_a_half_open_mouth_is_not_see_through(self):
        a, b = self.picture(mouth=0.0), self.picture(mouth=0.17)
        cheek = np.s_[300:320, 170:200]
        self.assertLess(abs(float(a[cheek].mean() - b[cheek].mean())), 6)

    def test_closed_eyes_read_as_closed(self):
        """A lit lid with no lash line looked like a blank white eyeball (26.12.2026)."""
        x, y, w, h = self.art.meta["lids"]
        ox, oy = self.art.meta["lids_at"]
        lid = self.art.sheet.copy(ox + 2 * w, oy, w, h)
        light = np.array([[lid.pixelColor(i, j).lightness() for i in range(60, 108)] for j in range(30, 80)])
        cheek = self.art.sheet.copy(150, 300, 30, 20)
        skin = np.mean([cheek.pixelColor(i, j).lightness() for i in range(30) for j in range(20)])
        self.assertLess(light.max(), skin * 1.5)
        self.assertLess(light.min(1).min(), skin * .45)                     # the line of the lashes

    def test_each_core_colours_her(self):
        from core import look
        tones = {}
        for kind in look.NAMES:
            art = Art.get(kind, wait=True)
            c = art.sheet.pixelColor(235, 300)
            tones[kind] = c.red(), c.green(), c.blue()
        self.assertGreater(tones["kor"][0], tones["kor"][2])
        self.assertGreater(tones["buz"][2], tones["buz"][0])
        self.assertGreater(tones["mor"][2], tones["mor"][1])

    def test_muted_is_dimmer(self):
        self.assertLess(self.picture(muted=True).mean(), self.picture().mean() * 0.85)

    def test_avatar_talks_through_the_same_audio_schedule(self):
        avatar = HoloAvatar()
        with patch.object(avatar._face, "paint") as paint:
            for _ in range(20):
                avatar.step(0.02, 0.8, speaking=True, v_open=1.0, v_wide=0.5, v_level=0.6,
                            v_seq=[(0.6, 1.0, 0.5)])
            avatar.paint(None, 100, 100, 50, QColor("cyan"), QColor("white"))
            self.assertGreater(paint.call_args.kwargs["mouth"], 0.5)
            self.assertGreater(paint.call_args.kwargs["wide"], 0.2)
            for _ in range(40):
                avatar.step(0.02, 0.0)
            avatar.paint(None, 100, 100, 50, QColor("cyan"), QColor("white"))
            self.assertLess(paint.call_args.kwargs["mouth"], 0.02)

    def test_unreadable_artwork_falls_back_to_the_core(self):
        from gui.hud import HudCanvas
        with patch("memory.config_manager.get_hud_style", return_value="face"):
            hud = HudCanvas("")
        self.addCleanup(hud.close)
        hud._tmr.stop()
        self.assertTrue(hud._face_shown())
        with patch.object(Art, "_error", "bozuk"):
            self.assertFalse(hud._face_shown())

    def test_the_old_face_is_gone(self):
        for name in ("core/avatar_mesh.py", "core/gideon_portrait.py", "core/hologram_face.py",
                     "core/hologram_finish.py", "gui/android_gl.py", "gui/hologram_glsl.py"):
            self.assertFalse((ROOT / name).exists(), name)

    def test_installed_copies_can_still_accept_an_update(self):
        # their own updater refuses a package without this file
        self.assertTrue((ROOT / "core/face_model.obj").exists())


if __name__ == "__main__":
    unittest.main()
