"""core/layouts.py: the words, the shares of a screen, what is not there; and on Windows a real window."""
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from core import layouts

ONE = [{"Flags": 1, "Work": (0, 0, 1000, 800)}]
TWO = [*ONE, {"Flags": 0, "Work": (1000, 0, 3000, 1000)}]


def win(h, exe, rect=(0, 0, 100, 100), state="normal", title=""):
    return {"hwnd": h, "exe": f"C:\\Program Files\\{exe}", "title": title or exe, "rect": rect, "state": state}


class Layouts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.moved, self.rows, self.on = {}, [], ONE
        for name, new in (("_path", lambda: Path(tmp.name) / "d.json"), ("windows", lambda: list(self.rows)), ("screens", lambda: self.on),
                          ("move", lambda h, box, st="normal": self.moved.update({h: (*map(int, box), st)})), ("_start", lambda _e: False)):
            p = mock.patch.object(layouts, name, new)
            p.start()
            self.addCleanup(p.stop)

    def test_words(self):
        self.assertEqual([layouts.place_of(x) for x in ("sola", "sağ üst köşeye", "tam ekran", "top_left", "alta", "ortala", "uzaya")],
                         ["left", "top_right", "full", "top_left", "bottom", "center", ""])

    def test_found_by_program_then_title(self):
        self.rows = [win(1, "chrome.exe", title="AutoCAD nasıl kurulur"), win(2, "acad.exe", title="villa.dwg")]
        self.assertEqual([w["hwnd"] for w in layouts.find("autocad", self.rows)], [2])
        self.assertEqual([w["hwnd"] for w in layouts.find("villa", self.rows)], [2])
        self.assertEqual(layouts.find("", self.rows), [])

    def test_put(self):
        self.rows = [win(1, "blender.exe", (1100, 10, 1500, 500))]
        self.on = TWO
        layouts.put("blender", "left")                                          # stays on the screen it is on
        self.assertEqual(self.moved[1], (1000, 0, 2000, 1000, "normal"))
        layouts.put("blender", "full", 1)
        self.assertEqual(self.moved[1], (0, 0, 1000, 800, "max"))
        self.assertIn("3. ekran yok", layouts.put("blender", "left", 3))
        self.assertIn("bulamadım", layouts.put("revit", "left"))

    def test_two_beside(self):
        self.rows = [win(1, "a.exe"), win(2, "b.exe")]
        layouts.beside("a", "b")
        self.assertEqual(self.moved, {1: (0, 0, 500, 800, "normal"), 2: (500, 0, 1000, 800, "normal")})
        self.assertIn("Açık değil: c", layouts.beside("a", "c"))

    def test_kept_by_share_and_put_back_on_another_screen(self):
        self.on = TWO
        self.rows = [win(1, "a.exe", (1000, 0, 2000, 1000)), win(2, "b.exe", (0, 0, 500, 800), "max"), win(3, "b.exe", (500, 0, 1000, 800))]
        layouts.save("Proje")
        self.on, self.rows = ONE, [win(8, "b.exe"), win(9, "b.exe"), win(7, "a.exe")]          # one screen, other handles
        said = layouts.restore("projemi")
        self.assertIn("3 pencere", said)
        self.assertEqual(self.moved[7], (0, 0, 500, 800, "normal"))
        self.assertEqual({self.moved[8][4], self.moved[9][4]}, {"max", "normal"})
        self.rows = [win(7, "a.exe")]
        self.assertIn("Yerleşmeyen: b", layouts.restore("", wait=0))
        self.assertIn("silindi", layouts.forget("proje"))
        self.assertIn("Kayıtlı düzen yok", layouts.restore(""))

    @unittest.skipUnless(sys.platform == "win32", "a real window")
    def test_a_real_window_goes_to_the_left_half(self):
        mock.patch.stopall()
        import importlib
        real = importlib.reload(layouts)
        code = "import tkinter as t; r=t.Tk(); r.title('FRIDAY deneme penceresi'); r.geometry('300x200+200+200'); r.after(60000,r.destroy); r.mainloop()"
        p = subprocess.Popen([sys.executable, "-c", code])
        self.addCleanup(p.kill)
        end = time.monotonic() + 30
        while time.monotonic() < end and not real.find("deneme penceresi", real.windows()):
            time.sleep(0.3)
        self.assertIn("yerleşti", real.put("deneme penceresi", "left", 1))
        time.sleep(0.5)
        w, screen = real.find("deneme penceresi", real.windows())[0], real.screens()[0]
        for got, want in zip(w["rect"], real.box(screen, "left")):
            self.assertLess(abs(got - want), 25)


if __name__ == "__main__":
    unittest.main()
