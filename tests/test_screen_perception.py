"""core/screenview + core/screenact: the logic behind reading and acting on the
screen, without a screen — element ranking, change detection, OCR parsing,
secret fields and the guards in front of every click and keystroke."""
import unittest
from unittest.mock import patch

from core import screenact as act
from core import screenview as sv
from core.screenview import Element, View


def el(eid, role, name, value="", x=10, y=10, w=80, h=24, **kw):
    return Element(eid=eid, role=role, name=name, value=value, left=x, top=y, width=w, height=h, **kw)


class ElementsAndViews(unittest.TestCase):
    def setUp(self):
        self.view = View(app="opera", title="Giriş", elements=[
            el(0, sv.ROLE_TEXT, "Kaydet"),                         # a label saying it
            el(1, sv.ROLE_BUTTON, "Kaydet", w=60),                 # the button that does it
            el(2, sv.ROLE_BUTTON, "Kaydet ve kapat", w=120),
            el(3, sv.ROLE_EDIT, "Şifre", value="hunter2", protected=True),
            el(4, sv.ROLE_BUTTON, "Gönder", enabled=False),
        ])

    def test_find_prefers_the_control_over_its_label(self):
        hits = self.view.find("kaydet")
        self.assertEqual(hits[0].eid, 1)
        self.assertEqual([h.eid for h in hits], [1, 0, 2])
        self.assertEqual(self.view.first("KAYDET VE KAPAT").eid, 2)
        self.assertEqual([h.eid for h in self.view.find(role=sv.ROLE_BUTTON, interactable_only=True)], [1, 2])
        self.assertIsNone(self.view.first("yok böyle bir şey"))

    def test_secret_value_never_leaves_the_element(self):
        d = self.view.by_id(3).to_dict()
        self.assertNotIn("value", d)
        self.assertTrue(d["protected"])
        self.assertNotIn("hunter2", str([e.to_dict(verbose=True) for e in self.view.elements]))

    def test_structure_digest_ignores_position_but_sees_changes(self):
        a = sv._digest_elements("app", "t", [el(0, sv.ROLE_BUTTON, "Tamam", x=10)])
        moved = sv._digest_elements("app", "t", [el(0, sv.ROLE_BUTTON, "Tamam", x=12)])
        renamed = sv._digest_elements("app", "t", [el(0, sv.ROLE_BUTTON, "İptal", x=10)])
        disabled = sv._digest_elements("app", "t", [el(0, sv.ROLE_BUTTON, "Tamam", enabled=False)])
        self.assertEqual(a, moved)
        self.assertNotEqual(a, renamed)
        self.assertNotEqual(a, disabled)

    def test_stable_digest_ignores_a_ticking_clock(self):
        base = [el(0, sv.ROLE_BUTTON, "Gönder")]
        t1 = sv._digest_stable("chat", "t", base + [el(1, sv.ROLE_TEXT, "12:00")])
        t2 = sv._digest_stable("chat", "t", base + [el(1, sv.ROLE_TEXT, "12:01")])
        dialog = sv._digest_stable("chat", "t", base + [el(2, sv.ROLE_DIALOG, "Emin misin?")])
        self.assertEqual(t1, t2)
        self.assertNotEqual(t1, dialog)

    def test_changed_errs_towards_looking_again(self):
        a, b = View(digest="x"), View(digest="x")
        self.assertFalse(sv.changed(a, b))
        self.assertTrue(sv.changed(a, View(digest="y")))
        self.assertTrue(sv.changed(a, View(digest="")))
        self.assertTrue(sv.changed(None, b))


class OcrParsing(unittest.TestCase):
    def scan(self, result, px=1.0):
        monitor = {"left": 100, "top": 50, "width": 800, "height": 600}
        with patch.object(sv, "_ocr_reader", return_value=lambda _img: result), \
             patch.object(sv, "_HAS_MSS", True), patch.object(sv, "_HAS_PIL", True), \
             patch.object(sv, "capture", return_value=(object(), monitor, px)):
            import time
            return sv._scan_ocr(monitor, time.monotonic() + 5)

    BOX = [[10, 20], [110, 20], [110, 44], [10, 44]]

    def test_rapidocr_shape(self):
        out = self.scan(([[self.BOX, "Dosya", 0.98], [self.BOX, "   ", 0.5]], 0.1))
        self.assertEqual([(e.name, e.left, e.top, e.width, e.height) for e in out],
                         [("Dosya", 110, 70, 100, 24)])

    def test_paddleocr_pages_are_flattened(self):
        out = self.scan([[[self.BOX, ("Düzen", 0.97)], [self.BOX, ("Görünüm", 0.9)]]])
        self.assertEqual([e.name for e in out], ["Düzen", "Görünüm"])
        self.assertEqual([e.eid for e in out], [0, 1])

    def test_retina_scale_and_tiny_boxes(self):
        tiny = [[0, 0], [2, 0], [2, 2], [0, 2]]
        out = self.scan(([[self.BOX, "Ara", 1.0], [tiny, "x", 1.0]], 0), px=2.0)
        self.assertEqual([(e.name, e.left, e.width) for e in out], [("Ara", 105, 50)])

    def test_garbage_and_empty_results(self):
        self.assertEqual(self.scan(None), [])
        self.assertEqual(self.scan(([], 0)), [])
        self.assertEqual(self.scan([["not a box", 5]]), [])


class ActingGuards(unittest.TestCase):
    def test_refusals_before_any_input(self):
        with patch.object(act, "_on_screen", return_value=True):
            secret = el(0, sv.ROLE_EDIT, "Şifre", protected=True)
            point, fail = act._resolve(secret, "type", for_typing=True)
            self.assertIsNone(point)
            self.assertIn("password", fail.error)
            # Clicking a secret field to focus it is allowed; typing into it is not.
            self.assertIsNotNone(act._resolve(secret, "click")[0])
            self.assertIn("disabled", act._resolve(el(1, sv.ROLE_BUTTON, "X", enabled=False), "click")[1].error)
            self.assertIn("no clickable area", act._resolve(el(2, sv.ROLE_BUTTON, "X", w=1), "click")[1].error)
            p, _ = act._resolve(el(3, sv.ROLE_BUTTON, "Tamam", x=100, y=200, w=40, h=20), "click")
            self.assertEqual((p.x, p.y, p.origin, p.label), (120, 210, "element", "Tamam"))
        with patch.object(act, "_on_screen", return_value=False):
            self.assertIn("off the screen", act._resolve(act.Point(-5, -5), "click")[1].error)
            self.assertIn("scroll it into view", act._resolve(el(4, sv.ROLE_BUTTON, "Aşağıda"), "click")[1].error)

    def test_key_names_follow_the_platform(self):
        with patch.object(act, "_OS", "mac"):
            self.assertEqual(act.normalise_key("ctrl"), "command")
            self.assertEqual(act.normalise_key("macctrl"), "ctrl")
        with patch.object(act, "_OS", "windows"):
            self.assertEqual(act.normalise_key("cmd"), "ctrl")
            self.assertEqual(act.normalise_key("Return"), "enter")
            self.assertEqual(act.normalise_key("escape"), "esc")

    def test_keys_never_go_to_the_assistants_own_window(self):
        sent = []
        fake = type("P", (), {"press": staticmethod(sent.append),
                              "hotkey": staticmethod(lambda *k: sent.append(k))})
        with patch.object(act, "available", return_value=(True, "")), \
             patch.object(act, "pyautogui", fake, create=True), patch("time.sleep"):
            with patch.object(act, "_self_has_keyboard", return_value=True):
                self.assertFalse(act.press("ctrl+s"))
            self.assertEqual(sent, [])
            with patch.object(act, "_self_has_keyboard", return_value=False), patch.object(act, "_OS", "windows"):
                self.assertTrue(act.press("ctrl + s"))
                self.assertTrue(act.press("enter", presses=2))
                self.assertFalse(act.press("  "))
        self.assertEqual(sent, [("ctrl", "s"), "enter", "enter"])

    def test_act_reads_well(self):
        self.assertEqual(str(act.Act(ok=True, action="click", target="Tamam", detail="(1,2)")),
                         "click 'Tamam' (1,2)")
        self.assertIn("FAILED", str(act._fail("type", "nope")))


if __name__ == "__main__":
    unittest.main()
