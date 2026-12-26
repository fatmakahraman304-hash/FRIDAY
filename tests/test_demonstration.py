"""Learning by watching: what is noted, what never is, and how it reaches the agent that does the job."""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from core import demonstration as demo, screen_agent as sa

FIELDS = {"ad": dict(kind="edit", name="Ad"), "pw": dict(kind="edit", name="Parola", secret=True), "kart": dict(kind="edit", name="Not"), "cvv": dict(kind="edit", name="CVV"),
          "btn": dict(kind="button", name="Kaydet"), "yok": dict(kind="pane", name="")}


class Fake:
    """A computer whose user is the test."""

    def __init__(self):
        self.keys, self.xy, self.under, self.cursor, self.win, self.values, self.asked = set(), (5, 5), "yok", "yok", ("fatura.exe", "Fatura", False), {}, []

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        pass

    def down(self, code):
        self.asked.append(code)
        return code in self.keys

    def pointer(self):
        return self.xy

    def _of(self, k):
        f = {"secret": False, **FIELDS[k]}
        return {**f, "id": k, "value": "" if f["secret"] else self.values.get(k, ""), "again": lambda: self._of(k)}

    def at(self, _x, _y):
        return self._of(self.under)

    def focused(self):
        return self._of(self.cursor)

    def window(self):
        return self.win


class User:
    def __init__(self):
        self.pc, self.t = Fake(), 100.0
        self.r = demo.Recorder(self.pc)

    def wait(self, s=.3):
        for _ in range(int(s / .05)):
            self.t += .05
            self.r.tick(self.t)

    def press(self, *codes, then=None):
        self.pc.keys = set(codes)
        self.r.tick(self.t)
        if then:
            then()
        self.pc.keys = set()
        self.wait()

    def click(self, what, x=None):
        self.pc.under, self.pc.xy = what, (x or 10 * len(what) + ord(what[0]), 40)
        self.press(1, then=lambda: setattr(self.pc, "cursor", what))

    def type(self, text):
        k = self.pc.cursor
        for c in text:
            self.pc.keys = {ord(c.upper())}
            self.pc.values[k] = self.pc.values.get(k, "") + c
            self.t += .01
            self.r.tick(self.t)
        self.pc.keys = set()

    def did(self):
        return [(s["action"], s["target"], s["text"]) for s in self.r.finish()]


class Watching(unittest.TestCase):
    def test_a_job_from_beginning_to_end(self):
        u = User()
        u.click("ad")
        u.type("Ayşe")
        u.click("btn")
        u.press(demo.CTRL, ord("S"))
        u.press(0x0D)
        self.assertEqual(u.did(), [("click", "Ad", ""), ("type", "Ad", "Ayşe"), ("click", "Kaydet", ""), ("hotkey", "ctrl+s", ""), ("press", "enter", "")])
        self.assertEqual(u.r.app, "fatura.exe")

    def test_letters_are_never_looked_at_while_typing(self):
        u = User()
        u.click("ad")
        u.pc.asked.clear()
        u.type("gizli")
        self.assertFalse({c for c in u.pc.asked if 0x30 <= c <= 0x5A})
        u.pc.asked.clear()
        u.press(demo.CTRL, demo.ALT, ord("Q"))                      # AltGr+Q is "@", typed text
        self.assertFalse({c for c in u.pc.asked if 0x30 <= c <= 0x5A})

    def test_passwords_cards_and_codes_are_left_to_the_user(self):
        u = User()
        u.click("pw")
        u.type("Sifre123")
        u.click("kart", 300)
        u.type("5555 4444 3333 1111")
        u.click("cvv", 400)
        u.type("123")
        did = u.did()
        self.assertEqual([t for a, _n, t in did if a == "type"], [demo.SECRET_TEXT] * 3)
        for bad in ("Sifre", "5555", "123"):
            self.assertNotIn(bad, str(did))

    def test_only_what_was_added_to_a_filled_field(self):
        u = User()
        u.pc.values["ad"] = "Sayın "
        u.click("ad")
        u.type("Ali")
        u.press(0x09, then=lambda: setattr(u.pc, "cursor", "btn"))  # Tab: the cursor is elsewhere before anybody looks
        self.assertEqual(u.did(), [("click", "Ad", ""), ("type", "Ad", "Ali"), ("press", "tab", "")])

    def test_double_click_window_change_and_own_window(self):
        u = User()
        u.click("btn")
        u.t -= .25
        u.click("btn")
        u.wait(1)
        u.pc.win = ("friday.exe", "FRIDAY", True)
        u.click("btn")
        u.pc.win = ("excel.exe", "Kitap", False)
        u.click("ad")
        self.assertEqual(u.did(), [("double_click", "Kaydet", ""), ("switch_window", "excel.exe", ""), ("click", "Ad", "")])


class Kept(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name) / "r.json"

    def test_what_was_shown_leads_and_is_not_replaced(self):
        steps = [{"action": "click", "target": f"Adım {n}", "text": ""} for n in range(30)]
        sa.save_shown("faturayı indir", "x.exe", steps, self.path)
        sa.save_recipe("faturayı indir", "x", [sa.Step(1, "click", target="Başka")], self.path)
        sa.save_recipe("faturayı indir hemen", "x", [sa.Step(1, "click", target="Başka")], self.path)
        got = sa.similar_recipes("faturayı indir hemen", self.path)
        self.assertTrue(got[0]["shown"])
        hint = sa.recipe_hint(got)
        self.assertIn("KULLANICI SANA GÖSTERDİ", hint)
        self.assertIn("Adım 29", hint)

    def test_a_full_store_lets_go_of_its_own_first(self):
        sa.save_shown("gösterilen", "x", [{"action": "click", "target": "a", "text": ""}], self.path)
        for n in range(sa.MAX_RECIPES + 5):
            sa.save_recipe(f"iş {n}", "x", [sa.Step(1, "click", target="a")], self.path)
        rows = sa.load_recipes(self.path)
        self.assertEqual((len(rows), rows[0]["goal"]), (sa.MAX_RECIPES, "gösterilen"))
        sa.forget_recipe("gösterilen", self.path)
        self.assertNotIn("gösterilen", [r["goal"] for r in sa.load_recipes(self.path)])


APP = r"""
import win32api, win32con, win32gui
def proc(h, m, w, l):
    if m == win32con.WM_DESTROY: win32gui.PostQuitMessage(0)
    return win32gui.DefWindowProc(h, m, w, l)
c = win32gui.WNDCLASS(); c.lpszClassName = 'FridayDeneme'; c.lpfnWndProc = proc; c.hbrBackground = 6
win32gui.RegisterClass(c)
S = win32con.WS_CHILD | win32con.WS_VISIBLE
h = win32gui.CreateWindowEx(win32con.WS_EX_TOPMOST, 'FridayDeneme', 'Friday deneme penceresi', win32con.WS_OVERLAPPEDWINDOW | win32con.WS_VISIBLE, 100, 100, 420, 260, 0, 0, 0, None)
win32gui.CreateWindow('STATIC', 'Musteri', S, 20, 24, 80, 24, h, 0, 0, None)
e = win32gui.CreateWindow('EDIT', '', S | win32con.WS_BORDER | win32con.WS_TABSTOP, 110, 20, 200, 26, h, 0, 0, None)
b = win32gui.CreateWindow('BUTTON', 'Kaydet', S | win32con.WS_TABSTOP, 110, 80, 120, 34, h, 0, 0, None)
win32gui.SetForegroundWindow(h)
print(*win32gui.GetWindowRect(e), *win32gui.GetWindowRect(b), flush=True)
win32gui.PumpMessages()
"""


@unittest.skipUnless(os.name == "nt" and (os.environ.get("GITHUB_ACTIONS") or os.environ.get("FRIDAY_REAL_MOUSE")),
                     "gerçek fareyi ve klavyeyi oynatır: yalnız GitHub'ın Windows'unda, sahibinin ekranında değil")
class RealWindows(unittest.TestCase):
    def test_a_real_window_is_watched(self):
        import ctypes
        app = subprocess.Popen([sys.executable, "-c", APP], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(app.kill)
        r = [int(v) for v in app.stdout.readline().split()]
        self.assertEqual(len(r), 8, "" if r else "deneme penceresi açılmadı: " + app.stderr.read()[-400:])
        time.sleep(1)
        u = ctypes.windll.user32

        def click(x, y):
            u.SetCursorPos(x, y)
            time.sleep(.2)
            u.mouse_event(2, 0, 0, 0, 0)
            time.sleep(.08)
            u.mouse_event(4, 0, 0, 0, 0)
            time.sleep(.6)
        if not u.SetCursorPos(r[0] + 5, r[1] + 5):
            self.skipTest("bu Windows'ta masaüstü yok")
        # the window belongs to the same python.exe as this test, which FRIDAY would rightly take for her own
        own = patch("core.screenview.is_own_pid", lambda pid: pid == os.getpid())
        own.start()
        self.addCleanup(own.stop)
        demo.start("deneme")
        time.sleep(1.5)
        click((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)
        for c in "ALI":
            u.keybd_event(ord(c), 0, 0, 0)
            time.sleep(.03)
            u.keybd_event(ord(c), 0, 2, 0)
            time.sleep(.05)
        time.sleep(.3)
        click((r[4] + r[6]) // 2, (r[5] + r[7]) // 2)
        name, program, steps, problem = demo.stop()
        demo.clear()
        print("[Göster]", name, program, steps, problem)
        self.assertEqual(problem, "")
        self.assertIn(("click", "Kaydet"), [(s["action"], s["target"]) for s in steps])
        self.assertIn("ali", [s["text"].lower() for s in steps if s["action"] == "type"])


if __name__ == "__main__":
    unittest.main()
