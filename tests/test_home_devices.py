"""Televisions, projectors and the modem by their address (core/home_devices.py, plugins/home_devices.py)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import adb_control as A
from core import home_devices as H
from core.trials import home_net as net
from core.trials._kit import server, use

HOME = net.HOME


class Addresses(unittest.TestCase):
    def test_only_the_home_network(self):
        self.assertEqual(H.private(" 192.168.1.20 "), "192.168.1.20")
        for bad in ("8.8.8.8", "127.0.0.1", "169.254.169.254", "172.32.0.1", "0.0.0.0", "::1", "televizyon", "192.168.1", "224.0.0.1"):
            with self.subTest(bad), self.assertRaises(H.Trouble):
                H.private(bad)

    def test_several_in_one_sentence(self):
        self.assertEqual(H.addresses("televizyon 192.168.1.20, projeksiyon 192.168.1.31 modem 192.168.1.1."), ["192.168.1.20", "192.168.1.31", "192.168.1.1"])

    def test_windows_says_it_in_its_own_language(self):
        with mock.patch.object(H.sys, "platform", "win32"):
            with mock.patch.object(H, "_said", lambda _c: "  Ağ Hedefi   Ağ Maskesi\n     0.0.0.0          0.0.0.0      192.168.1.1     192.168.1.34     35\n"):
                self.assertEqual(H.gateway(), "192.168.1.1")
            with mock.patch.object(H, "_said", lambda _c: "  192.168.1.20   64-1c-b0-aa-bb-cc   dinamik\n  192.168.1.255  ff-ff-ff-ff-ff-ff  statik\n  224.0.0.22  01-00-5e-00-00-16  statik"):
                self.assertEqual(H.neighbours(), {"192.168.1.20": "64:1C:B0:AA:BB:CC"})

    def test_linux(self):
        with mock.patch.object(H.sys, "platform", "linux"), mock.patch.object(H, "_said", lambda _c: "192.168.1.20 dev wlan0 lladdr 64:1c:b0:aa:bb:cc REACHABLE"):
            self.assertEqual(H.neighbours(), {"192.168.1.20": "64:1C:B0:AA:BB:CC"})


class Trials(unittest.TestCase):
    def test_televisions_and_projector(self):
        self.assertTrue(net._televisions(None)[0])

    def test_modem(self):
        self.assertTrue(net._modem(None)[0])


class Ways(unittest.TestCase):
    def test_sony(self):
        tv = {"volume": 10, "power": "active", "app": "", "ircc": []}

        def answer(_m, path, body, h):
            if path.endswith("/ircc"):
                tv["ircc"].append(body.decode().split("<IRCCCode>")[1].split("<")[0])
                return 200, "<ok/>", "text/xml"
            q = json.loads(body)
            if q["method"] == "getInterfaceInformation":
                return 200, {"result": [{"modelName": "KD-55", "productName": "BRAVIA"}]}
            if h.get("X-Auth-Psk", h.get("X-Auth-PSK")) != "1234":
                return 403, {"error": [403, "Forbidden"]}
            p = (q["params"] or [{}])[0]
            if q["method"] == "setAudioVolume":
                tv["volume"] = int(p["volume"])
            if q["method"] == "setPowerStatus":
                tv["power"] = "active" if p["status"] else "standby"
            if q["method"] == "setActiveApp":
                tv["app"] = p["uri"]
            return 200, {"result": {"getVolumeInformation": [[{"target": "speaker", "volume": tv["volume"]}]], "getPowerStatus": [{"status": tv["power"]}],
                                    "getRemoteControllerInfo": [{}, [{"name": "Home", "value": "KOD=="}]], "getApplicationList": [[{"title": "YouTube", "uri": "yt://1"}]]}.get(q["method"], [])}
        with server(answer) as (url, _s), net.house({"sony": int(url.rsplit(":", 1)[1])}) as saved, mock.patch.object(H.time, "sleep", lambda _s: None):
            first = use("home_devices", {"action": "add", "ip": HOME, "device": "Sony"})
            self.assertIn("EKSİK", first)
            self.assertFalse(saved)
            self.assertIn("KURULAMADI", use("home_devices", {"action": "add", "ip": HOME, "device": "Sony", "code": "yanlis"}))
            self.assertIn("HAZIR", use("home_devices", {"action": "add", "ip": HOME, "device": "Sony", "code": "1234"}))
            self.assertIn("ses 25", use("home_devices", {"action": "volume", "value": "25"}))
            use("home_devices", {"action": "app", "value": "YouTube'u"})
            use("home_devices", {"action": "key", "key": "home", "times": 2})
            self.assertIn("kapandı", use("home_devices", {"action": "off"}))
        self.assertEqual((tv["volume"], tv["app"], tv["ircc"], tv["power"]), (25, "yt://1", ["KOD=="] * 2, "standby"))

    def test_roku(self):
        did = []

        def answer(m, path, _b, _h):
            if m == "GET":
                return 200, "<device-info><model-name>Express</model-name><wifi-mac>aa:bb:cc:dd:ee:02</wifi-mac><power-mode>PowerOn</power-mode></device-info>", "text/xml"
            did.append(path)
            return 200, ""
        with server(answer) as (url, _s), net.house({"roku": int(url.rsplit(":", 1)[1])}), mock.patch("core.youtube_find.first", lambda _q: ("abcdefghijk", "Boğaz")):
            self.assertIn("HAZIR", use("home_devices", {"action": "add", "ip": HOME}))
            self.assertIn("Boğaz", use("home_devices", {"action": "youtube", "value": "boğaz"}))
            use("home_devices", {"action": "input", "value": "HDMI 3"})
            use("home_devices", {"action": "off"})
        self.assertEqual(did, ["/launch/837?contentId=abcdefghijk", "/keypress/InputHDMI3", "/keypress/PowerOff"])

    def test_any_television_by_upnp_and_one_that_does_not_obey(self):
        tv = {"v": 10, "deaf": False}

        def answer(_m, path, body, _h):
            if path == "/d.xml":
                return 200, ("<root><device><friendlyName>Vestel &lt;do this&gt;</friendlyName><serviceList><service><serviceType>urn:schemas-upnp-org:service:RenderingControl:1</serviceType>"
                             "<controlURL>/rc</controlURL></service><service><serviceType>urn:schemas-upnp-org:service:AVTransport:1</serviceType><controlURL>http://8.8.8.8/x</controlURL></service>"
                             "</serviceList></device></root>"), "text/xml"
            if b"SetVolume" in body and not tv["deaf"]:
                tv["v"] = int(body.split(b"<DesiredVolume>")[1].split(b"<")[0])
            return 200, f"<r><CurrentVolume>{tv['v']}</CurrentVolume></r>", "text/xml"
        with server(answer) as (url, _s), net.house({}, ssdp=lambda *_a, **_k: {HOME: {url + "/d.xml"}}) as saved:
            self.assertIn("HAZIR", use("home_devices", {"action": "add", "ip": HOME}))
            self.assertNotIn("AVTransport", saved["devices"]["Televizyon"]["services"])          # a device may not send FRIDAY elsewhere
            self.assertNotIn("<", saved["devices"]["Televizyon"]["model"])
            self.assertIn("ses 30", use("home_devices", {"action": "volume", "value": "30"}))
            tv["deaf"] = True
            self.assertIn("hâlâ 30", use("home_devices", {"action": "volume", "value": "50"}))

    def test_a_document_with_entities_is_refused(self):
        with self.assertRaises(ValueError):
            H._xml(b'<!DOCTYPE a [<!ENTITY x "y">]><a>&x;</a>')

    def test_the_owner_says_no_on_the_television(self):
        lg = net.Lg()
        lg.allow = False
        with net.sockets(lg.talk) as port, net.house({"lg": port}) as saved, mock.patch.object(H, "upnp", lambda _i: {"name": "LG TV", "maker": "LG", "model": "", "services": {}}):
            self.assertIn("reddetti", use("home_devices", {"action": "add", "ip": HOME}))
        self.assertFalse(saved)

    def test_unknown_and_silent(self):
        with net.house({}):
            with mock.patch.object(H, "identify", lambda _ip: ("", {"open": []})):
                self.assertIn("cevap vermiyor", use("home_devices", {"action": "add", "ip": HOME}))
            with mock.patch.object(H, "identify", lambda _ip: ("", {"open": [80]})):
                said = use("home_devices", {"action": "add", "ip": HOME})
            self.assertIn("TANINMADI", said)
            self.assertNotIn("HAZIR", said)


class Android(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = mock.patch.object(A, "_STATE", Path(tmp.name) / "a.json")
        p.start()
        self.addCleanup(p.stop)
        self.real = A.devices

    def test_projector_gets_the_alici_by_itself_after_the_owner_allowed(self):
        answers, did, told = [(False, "Projeksiyonun ekranında izin verilsin mi"), (True, "öğrenildi")], [], []

        def learn(name, ip, kind):
            ok = answers.pop(0)
            if ok[0]:
                A._save({"devices": {name: {"ip": ip, "kind": kind, "maker": "Magcubic", "model": "HY320", "apps": []}}, "last": name})
            return ok
        with net.house({}), mock.patch.object(A, "devices", self.real), mock.patch.object(A, "adb_path", lambda **_k: "adb"), mock.patch.object(H, "identify", lambda _ip: ("android", {"model": "x"})), \
                mock.patch.object(H, "is_open", lambda *_a: True), mock.patch.object(A, "learn", learn), mock.patch.object(H.time, "sleep", lambda _s: None), \
                mock.patch("core.projector_link.repair", lambda n: did.append(n) or (False, "ortak hafıza kurulu değil")):
            how, said = H.install(HOME, "Projeksiyon", "", told.append)
        self.assertEqual(how, "ready")
        self.assertIn("HY320", said)
        self.assertEqual(did, ["Projeksiyon"])
        self.assertIn("telefondan kumanda henüz değil", said)
        self.assertIn("Her zaman izin ver", told[0])

    def test_debugging_is_off(self):
        with net.house({}), mock.patch.object(A, "adb_path", lambda **_k: "adb"), mock.patch.object(H, "identify", lambda _ip: ("android", {"model": "x"})):
            self.assertIn("Kablosuz hata ayıklama", use("home_devices", {"action": "add", "ip": HOME}))

    def test_a_projector_that_says_nothing_about_itself_is_told_how_to_open_up(self):
        with net.house({}), mock.patch.object(A, "adb_path", lambda **_k: "adb"), mock.patch.object(H, "identify", lambda _ip: ("", {"open": [80]})):
            said = use("home_devices", {"action": "add", "ip": HOME, "device": "projeksiyon"})
        self.assertIn("EKSİK", said)
        self.assertIn("6 haneli kod", said)

    def test_the_named_one_gets_the_order(self):
        A._save({"devices": {"Salon TV": {"ip": "192.168.1.5"}, "TV": {"ip": "192.168.1.6"}}, "last": "Salon TV"})
        self.assertEqual(A.resolve("tv")[0], "TV")

    def test_a_projector_known_to_adb_needs_no_adding(self):
        A._save({"devices": {"Projeksiyon": {"ip": "192.168.1.9:41234", "kind": "projector", "model": "HY320"}}, "last": "Projeksiyon"})
        with net.house({}), mock.patch.object(A, "devices", self.real), mock.patch.object(A, "press", lambda k, n, t=1: (True, f"{k} {n} {t}")):
            self.assertIn("home Projeksiyon", use("home_devices", {"action": "key", "key": "home"}))


class Moved(unittest.TestCase):
    def test_another_address_from_the_modem(self):
        seen = []

        def order(w):
            seen.append(w.ip)
            if w.ip == "192.168.1.5":
                raise TimeoutError("yok")
            return "oldu"
        with net.house({}) as saved, mock.patch.object(H, "sweep", lambda: []), mock.patch.object(H, "neighbours", lambda: {"192.168.1.8": "AA"}):
            saved["devices"] = {"TV": {"kind": "lg", "ip": "192.168.1.5", "mac": "AA"}}
            self.assertEqual(H.act("TV", order), "oldu")
            self.assertEqual(saved["devices"]["TV"]["ip"], "192.168.1.8")
        self.assertEqual(seen, ["192.168.1.5", "192.168.1.8"])

    def test_which_one(self):
        with net.house({}) as saved:
            saved["devices"] = {"Salon TV": {"kind": "lg", "ip": "1", "type": "tv"}, "Mutfak TV": {"kind": "lg", "ip": "2", "type": "tv"}, "Modem": {"kind": "modem", "ip": "3"}}
            self.assertIn("Hangisi", use("home_devices", {"action": "off"}))
            self.assertIn("Hangisi", use("home_devices", {"action": "off", "device": "televizyon"}))
            self.assertIn("adında bir cihaz yok", use("home_devices", {"action": "off", "device": "yatak odası tv"}))


if __name__ == "__main__":
    unittest.main()
