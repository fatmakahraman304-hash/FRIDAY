"""The projector's own engine for the devices of the house (HomeDevices.java), against the same stand-ins as the computer's: what the phone
can do while the computer is off."""
import base64
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from core.trials import home_net as net
from core.trials._kit import server

ROOT = Path(__file__).resolve().parents[1]
JAVAC, JAVA = shutil.which("javac"), shutil.which("java")
HOME = net.HOME


@unittest.skipUnless(JAVAC and JAVA, "JDK not installed")
class Alici(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.classes = tmp.name
        src = [ROOT / "android-receiver/app/src/main/java/com/friday/alici/HomeDevices.java", ROOT / "tests/java/com/friday/alici/HomeCli.java", *(ROOT / "tests/java/org/json").glob("*.java")]
        r = subprocess.run([JAVAC, "-encoding", "UTF-8", "--release", "17", "-d", cls.classes, *map(str, src)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        if r.returncode:
            raise AssertionError(r.stderr)

    def engine(self, **ports):
        p = subprocess.Popen([JAVA, "-cp", self.classes, "com.friday.alici.HomeCli"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
        self.addCleanup(p.wait, 10)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.stdin.close)
        p.stdin.write(json.dumps(ports) + "\n")
        self.told = []

        def ask(order="", **more):
            p.stdin.write((order if order in ("?", "#") else json.dumps({"action": order, **more})) + "\n")
            p.stdin.flush()
            while True:
                line = p.stdout.readline().strip()
                self.assertTrue(line, "the engine ended")
                text = base64.b64decode(line.lstrip("+") if line.startswith("+") else line).decode()
                if not line.startswith("+"):
                    return text
                self.told.append(text)
        return ask

    def test_lg(self):
        lg = net.Lg()
        about = ('<root><device><friendlyName>LG webOS TV</friendlyName><manufacturer>LG Electronics</manufacturer><modelName>OLED55</modelName></device></root>', "text/xml")
        with server(lambda *_a: (200, *about)) as (url, _s), net.sockets(lg.talk) as port, announcer(url + "/d.xml") as ssdp:
            lg.port = port
            ask = self.engine(lg=port, ssdp=ssdp)
            self.assertIn("Kurulu cihaz yok", ask("volume", value="20"))
            self.assertIn("HAZIR — Salon TV: LG OLED55", ask("add", ip=HOME, device="Salon TV"))
            self.assertTrue(any("Evet" in t for t in self.told))
            self.assertIn("ses 20 (cihazdan okundu)", ask("volume", value="20", device="salon televizyonu"))
            self.assertIn("ses 15", ask("volume_down", value="5"))
            for act, more in (("app", {"value": "Netflix"}), ("input", {"value": "hdmi 2"}), ("key", {"key": "ana ekran"}), ("youtube", {"value": "https://youtu.be/abcdefghijk"}), ("mute", {}), ("off", {"device": "televizyon"})):
                self.assertIn("Salon TV", ask(act, **more))
            self.assertIn(("system.launcher/launch", {"id": "netflix"}), lg.did)
            self.assertIn(("tv/switchInput", {"inputId": "HDMI_2"}), lg.did)
            self.assertIn("system/turnOff", dict(lg.did))
            self.assertIn("abcdefghijk", str(lg.did))
            self.assertEqual((lg.keys, lg.volume, lg.asked), (["HOME"], 15, 1))
            self.assertIn("anahtar1", ask("?"))
            self.assertNotIn("anahtar1", ask("#"))                        # the list other devices read holds no key

    def test_samsung(self):
        sam = net.Samsung()
        with server(sam.http) as (url, _s), net.sockets(sam.talk) as port:
            http = int(url.rsplit(":", 1)[1])
            with bridge(http, port) as both:
                ask = self.engine(samsung=both)
                self.assertIn("HAZIR", ask("add", ip=HOME))
                self.assertIn("3 kez", ask("volume_up", value="3"))
                self.assertIn("sayıyla", ask("volume", value="20"))
                self.assertIn("kabul edildi", ask("app", value="netflix"))
                self.assertIn("kapandı", ask("off"))
                self.assertIn("zaten kapalı", ask("off"))
        self.assertEqual(sam.keys, ["KEY_VOLUP"] * 3 + ["KEY_POWER"])
        self.assertTrue(all(sam.tokens[1:]) and not sam.tokens[0])

    def test_sony_shows_a_code_and_its_leave_is_renewed(self):
        tv = net.Sony()
        with server(tv.http) as (url, _s):
            ask = self.engine(sony=int(url.rsplit(":", 1)[1]))
            self.assertIn("4 haneli", ask("add", ip=HOME, device="Yatak odası"))
            self.assertIn("HAZIR — Yatak odası", ask("add", code="4821"))
            tv.n += 1
            tv.leave = f"auth={tv.n}"
            self.assertIn("ses 30", ask("volume", value="30"))
            self.assertIn("açıldı", ask("app", value="youtube"))
            self.assertIn("basıldı", ask("key", key="home"))
            self.assertIn("kapandı", ask("off"))
        self.assertEqual((tv.volume, tv.app, tv.ircc, tv.power), (30, "yt://1", ["KOD=="], "standby"))

    def test_projector_modem_and_roku(self):
        with net.beamer("sifre") as (port, state):
            ask = self.engine(pjlink=port)
            self.assertIn("KURULAMADI", ask("add", ip=HOME))
            self.assertIn("HAZIR — Projeksiyon", ask("add", ip=HOME, code="sifre"))
            ask("on", device="projeksiyonu")
            ask("input", value="hdmi 2")
            self.assertEqual((state["POWR"], state["INPT"]), ("1", "32"))
            self.assertIn("silindi", ask("forget"))
        did = []

        def roku(m, path, _b, _h):
            if m == "GET":
                return 200, "<device-info><model-name>Express</model-name><power-mode>PowerOn</power-mode></device-info>", "text/xml"
            did.append(path)
            return 200, ""
        with server(roku) as (url, _s):
            ask = self.engine(roku=int(url.rsplit(":", 1)[1]))
            ask("add", ip=HOME)
            ask("youtube", value="abcdefghijk")
            ask("off")
        self.assertEqual(did, ["/launch/837?contentId=abcdefghijk", "/keypress/PowerOff"])

        def modem(_m, path, _b, _h):
            return (200, net._MODEM, "text/xml") if path == "/desc.xml" else (200, "<r><NewConnectionStatus>Connected</NewConnectionStatus><NewUptime>100800</NewUptime></r>", "text/xml")
        with server(modem) as (url, _s), announcer(url + "/desc.xml") as ssdp:
            ask = self.engine(gateway=HOME, ssdp=ssdp)
            self.assertIn("HAZIR — Modem: Huawei HG", ask("add", ip=HOME))
            self.assertIn("internet bağlı, 1 gün 4 saattir", ask("status", device="modem"))
            self.assertIn("kapatılamaz", ask("off", device="modem"))
            self.assertIn("televizyon ya da projeksiyon yok", ask("volume", value="20"))

    def test_only_the_home_network_and_what_the_computer_shares(self):
        ask = self.engine(strict=True)
        for bad in ("8.8.8.8", "127.0.0.1", "169.254.169.254", "192.168.1.999"):
            self.assertIn("KURULAMADI", ask("add", ip=bad))
        ask("share", devices={"Salon TV": {"kind": "lg", "ip": "192.168.1.5", "token": "k1"}, "Kutu": {"kind": "android", "ip": "192.168.1.6"}})
        self.assertEqual([d["name"] for d in json.loads(ask("#"))], ["Salon TV"])
        ask("share", devices={"Salon TV": {"kind": "lg", "ip": "192.168.1.5"}})                      # without the key: the one here stays
        self.assertIn("k1", ask("?"))
        self.assertIn("ev ağının adresi değil", ask("share", devices={"Kötü": {"kind": "lg", "ip": "8.8.8.8"}}))
        ask("share", devices={"Salon TV": None})
        self.assertEqual(json.loads(ask("#")), [])


class announcer:
    """Answers the "who is there" of UPnP with where the description is."""

    def __init__(self, where):
        self.where = where

    def __enter__(self):
        import socket
        import threading
        self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.s.bind((HOME, 0))

        def live():
            while True:
                try:
                    _raw, at = self.s.recvfrom(2048)
                    self.s.sendto(f"HTTP/1.1 200 OK\r\nLOCATION: {self.where}\r\n\r\n".encode(), at)
                except OSError:
                    return
        threading.Thread(target=live, daemon=True).start()
        return self.s.getsockname()[1]

    def __exit__(self, *_a):
        self.s.close()


class bridge:
    """One door for both of a Samsung's voices: what asks for a websocket goes to the one, the rest to the other."""

    def __init__(self, http, ws):
        self.http, self.ws = http, ws

    def __enter__(self):
        import socket
        import threading
        self.s = socket.create_server((HOME, 0))

        def pour(a, b):
            try:
                while data := a.recv(65536):
                    b.sendall(data)
            except OSError:
                pass
            for x in (a, b):
                try:
                    x.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

        def one(c):
            with c:
                try:
                    first = c.recv(65536)
                except OSError:
                    return
                if not first:
                    return
                with socket.create_connection((HOME, self.ws if b"websocket" in first.lower() else self.http)) as o:
                    o.sendall(first)
                    threading.Thread(target=pour, args=(c, o), daemon=True).start()
                    pour(o, c)

        def live():
            while True:
                try:
                    c, _at = self.s.accept()
                except OSError:
                    return
                threading.Thread(target=one, args=(c,), daemon=True).start()
        threading.Thread(target=live, daemon=True).start()
        return self.s.getsockname()[1]

    def __exit__(self, *_a):
        self.s.close()


if __name__ == "__main__":
    unittest.main()
