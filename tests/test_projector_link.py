"""The computer ties the projector's Alıcı to the phone and repairs it, without a step for the user."""
import base64
import json
import unittest
from unittest import mock

from core import adb_control as A
from core import projector_link as pl
from core import sync_hub


class Projector:
    """A projector with the Alıcı on it, as ADB shows it."""

    def __init__(self, installed=52, linked=False, line=True, wakes=True, button=True):
        self.installed, self.linked, self.line, self.wakes, self.button = installed, linked, line, wakes, button
        self.asked, self.code, self.ran, self.hands = False, "", [], True

    def shell(self, cmd, name="", timeout=20):
        self.ran.append(cmd)
        if "setup?s=" in cmd:
            self.asked, self.code = self.button, cmd.split("setup?s=")[1].rstrip("'")
        elif "force-stop" in cmd:
            self.line = self.wakes
            self.hands = False
        elif "settings delete" in cmd:
            self.hands = True
        elif "dumpsys accessibility" in cmd:
            return True, "  Bound services:{" + ("Service[label=FRIDAY Alıcı, x]" if self.hands else "") + "}"
        elif "uiautomator" in cmd:
            rows = [("com.other", "BAĞLAN", "[0,0][10,10]"), (A.ALICI_PKG, "Bağlantı: " + ("kurulu" if self.linked else "kurulmadı — 2. adım")
                    + "&#10;FRIDAY HTTPS köprüsü: " + ("HTTPS bağlı" if self.line else "HTTPS bağlanıyor"), "[0,0][900,300]")]
            if self.asked:
                rows = [(A.ALICI_PKG, "İPTAL", "[100,400][200,440]"), (A.ALICI_PKG, "BAĞLAN", "[300,400][400,440]")]
            return True, "x\n<?xml version='1.0'?><hierarchy>" + "".join(f'<node package="{p}" text="{t}" bounds="{b}"/>' for p, t, b in rows) + "</hierarchy>"
        return True, ""

    def tap(self, x, y, name=""):
        if self.asked and (x, y) == (350, 420):
            self.asked, self.linked = False, True
        return True, ""

    def install(self, name="", **how):
        self.installed = 52
        return True, ""


class Repair(unittest.TestCase):
    def repair(self, p, memory=True):
        clock = [0.0]
        for what in (mock.patch.object(A, "_target", return_value=("1:5555", "Salon")), mock.patch.object(A, "resolve", return_value=("Salon", {"ip": "1"})),
                     mock.patch.object(A, "shell", p.shell), mock.patch.object(A, "tap", p.tap), mock.patch.object(A, "install_receiver", p.install),
                     mock.patch.object(A, "receiver_versions", lambda _n="": (p.installed, 52)), mock.patch.object(A, "press", return_value=(True, "")),
                     mock.patch.object(pl.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s)), mock.patch.object(pl.time, "monotonic", lambda: clock[0]),
                     mock.patch.object(sync_hub, "settings", return_value={"github_token": "t" * 30, "gist_id": "a" * 32, "memory_secret": "b" * 64} if memory else {}),
                     mock.patch.object(sync_hub, "github_login", return_value="")):
            self.enterContext(what)
        return pl.repair()

    def test_from_nothing_to_linked(self):
        p = Projector(installed=0)
        ok, said = self.repair(p)
        self.assertTrue(ok, said)
        self.assertIn("kurdum, telefonuna bağladım", said)
        kept = json.loads(base64.urlsafe_b64decode(p.code + "=" * (-len(p.code) % 4)))
        self.assertEqual((kept["i"], kept["d"], kept["m"], kept["g"]), ("a" * 32, "Salon", "b" * 64, ""))        # the Gemini key has no business there
        self.assertTrue(any("logcat -c" in c for c in p.ran))

    def test_what_works_is_left_alone(self):
        p = Projector(linked=True)
        ok, said = self.repair(p)
        self.assertTrue(ok and said.startswith("Projeksiyon hazır"), said)
        self.assertFalse(any("setup?s=" in c or "force-stop" in c for c in p.ran))

    def test_a_silent_line_is_started_again(self):
        p = Projector(linked=True, line=False)
        ok, said = self.repair(p)
        self.assertTrue(ok and "eniden başlattım" in said, said)
        self.assertTrue(p.hands)                                         # its keys work again too
        ok, said = self.repair(Projector(linked=True, line=False, wakes=False))
        self.assertTrue(not ok and "internet" in said, said)

    def test_what_cannot_be_done_is_said(self):
        ok, said = self.repair(Projector(button=False))
        self.assertTrue(not ok and "onay penceresi" in said, said)
        ok, said = self.repair(Projector(), memory=False)
        self.assertTrue(not ok and "ortak hafıza" in said, said)

    def test_in_the_background_it_never_covers_a_film(self):
        for front, devices, times in (("com.netflix.ninja", [], 0), ("com.home", [{"kind": "receiver"}], 0), ("com.home", [], 1)):
            with mock.patch.object(A, "resolve", return_value=("Salon", {"ip": "1"})), mock.patch.object(A, "connect", return_value=(True, "")), \
                    mock.patch.object(A, "now_playing", return_value=front), mock.patch.object(A, "_stock_home", return_value="com.home/.Main"), \
                    mock.patch.object(sync_hub, "setup_code", return_value="x"), mock.patch.object(sync_hub, "devices", return_value=devices), \
                    mock.patch.object(sync_hub, "device_online", return_value=True), mock.patch.object(pl, "_tended", float("-inf")), \
                    mock.patch.object(pl, "repair", return_value=(True, "hazır")) as repair:
                pl.tend()
                pl.tend()
            self.assertEqual(repair.call_count, times, front)


if __name__ == "__main__":
    unittest.main()
