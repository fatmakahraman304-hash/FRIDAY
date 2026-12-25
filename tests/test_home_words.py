"""The computer and the room light, told the way they are told at home."""
import socket
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from actions import computer_settings as cs
from plugins import wiz_light as w

QUERY = w._query

class Settings(unittest.TestCase):
    def test_turkish_words(self):
        for said, want in {"sesi kıs": ("volume_down", None), "sesi 10 kıs": ("volume_down", 10), "sesi yüzde kırk yap": ("volume_set", 40), "sesi yarıya indir": ("volume_set", 50),
                           "sesi 20 artır": ("volume_up", 20), "parlaklığı yüzde yirmi artır": ("brightness_up", 20), "parlaklığı 40 yap": ("brightness_set", 40), "ekranı kapat": ("sleep_display", None),
                           "bilgisayarı kapat": ("shutdown", None), "karanlık moda geç": ("dark_mode", "on"), "açık temaya geç": ("dark_mode", "off"), "sesi yüzde otuz beşe getir": ("volume_set", 35), "sesi yirmiye kıs": ("volume_set", 20), "sesi yirmi kıs": ("volume_down", 20), "sesi 10'a düşür": ("volume_set", 10),
                           "sesi yetmişe yükselt": ("volume_set", 70), "parlaklığı yarıya düşür": ("brightness_set", 50), "sesi elliye getir": ("volume_set", 50), "sesi bir tık aç": ("volume_up", None), "sesi dörde getir": ("volume_set", 4), "geri dön": ("go_back", None),
                           "sesi kapatma": ("", None), "sesli oku": ("", None), "volume to 30": ("volume_set", 30)}.items():
            with self.subTest(said):
                got = cs._detect_action(said)
                self.assertEqual((got["action"], got["value"]), want)

    def test_dark_stays_dark(self):
        """'Karanlık moda geç' used to flip the theme: said twice, the screen turned white."""
        state = {"dark": True}
        with mock.patch.object(cs, "_PYAUTOGUI", True), mock.patch.object(cs, "dark_mode_get", lambda: state["dark"]), mock.patch.object(cs, "dark_mode_set", lambda d: state.update(dark=d)):
            self.assertIn("status=done", cs.computer_settings({"action": "dark_mode", "value": "on"}))
            self.assertTrue(state["dark"])
            cs.computer_settings({"action": "dark_mode", "value": "off"})
            self.assertFalse(state["dark"])


class Light(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bulbs = {"192.168.1.5": {"mac": "aa", "state": True, "dimming": 50, "temp": 3000}, "192.168.1.6": {"mac": "bb", "state": False, "dimming": 80}}

        def ask(ip, method, params=None):
            if ip not in self.bulbs:
                raise socket.timeout
            if method == "setPilot":
                self.bulbs[ip].update({**params, **({"temp": params["temp"] + 1} if "temp" in params else {})})       # a bulb rounds
                return {"success": True}
            return dict(self.bulbs[ip])
        for patch in (mock.patch.object(w, "_query", ask), mock.patch.object(w, "_discover", lambda: {k: dict(v) for k, v in self.bulbs.items()}), mock.patch.object(w.time, "sleep", lambda _s: None),
                      mock.patch.object(w, "_file", lambda: Path(tmp.name) / "wiz.json")):
            patch.start()
            self.addCleanup(patch.stop)

    def test_every_bulb_and_the_named_one(self):
        self.assertIn("2 ampul: açıldı", w.run({"action": "on"}))
        w.run({"action": "name", "light": "masa lambası", "ip": "192.168.1.5"})
        self.bulbs["192.168.1.9"] = self.bulbs.pop("192.168.1.5")            # the router gave it another address
        self.assertIn("masa lambası: kapandı", w.run({"action": "off", "light": "masayı"}))
        self.assertEqual((self.bulbs["192.168.1.9"]["state"], self.bulbs["192.168.1.6"]["state"]), (False, True))
        self.assertIn("adında bir ampul yok", w.run({"action": "off", "light": "mutfak"}))
        self.assertTrue(self.bulbs["192.168.1.6"]["state"])

    def test_colours_steps_and_no_false_done(self):
        self.assertIn("doğrulandı", w.run({"action": "color", "color": "sıcak beyaz", "ip": "192.168.1.5"}))      # 2701 K is 2700 K
        self.assertIn("bilmiyorum", w.run({"action": "color", "color": "sevgi", "ip": "192.168.1.5"}))
        self.assertIn("%25", w.run({"action": "dimmer", "ip": "192.168.1.5"}))
        with mock.patch.object(w, "_same", lambda *_a: False):
            self.assertIn("doğrulanamadı", w.run({"action": "on", "ip": "192.168.1.5"}))

    def test_a_colour_the_way_it_is_said(self):
        for said, want in {"maviye": (0, 0, 255), "maviden sarıya": (255, 190, 0), "kırmızıdan maviye": (0, 0, 255), "moru": (140, 0, 255), "gece mavisi": (0, 0, 255), "amber": (255, 130, 0),
                           "açık mavi": (102, 102, 255), "sıcağa": 2700, "gün ışığına": 5500, "maviden beyaza": 4200, "soğuk beyaza": 6200, "krem": 3000}.items():
            with self.subTest(said):
                self.assertEqual(w._colour(said), {"temp": want} if isinstance(want, int) else dict(zip("rgb", want)))
        for said in ("kırmızı ve yeşil", "rengi", "koyu", ""):
            with self.subTest(said), self.assertRaises(ValueError):
                w._colour(said)

    def test_a_lost_packet_is_asked_again(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        srv.bind(("127.0.0.1", 0))
        self.addCleanup(srv.close)
        import json
        import threading

        def answer():
            srv.recvfrom(4096)                                                 # the first question is lost
            _raw, at = srv.recvfrom(4096)
            srv.sendto(json.dumps({"method": "getPilot", "result": {"state": True}}).encode(), at)
        threading.Thread(target=answer, daemon=True).start()
        real = socket.socket

        class Near(real):
            def connect(self, _addr):
                return super().connect(srv.getsockname())
        with mock.patch.object(w.socket, "socket", Near):
            self.assertEqual(QUERY("192.168.1.5", "getPilot"), {"state": True})


if __name__ == "__main__":
    unittest.main()
