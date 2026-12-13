"""Projector: find it on the network, pair with a code, follow it when its
address changes, and let FRIDAY drive it with the remote (fakes, no device)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import adb_control as A
from core import projector_agent as pa

MDNS = """List of discovered mdns services
adb-R28M1234-AbCdEf	_adb-tls-connect._tcp.	192.168.1.44:37425
adb-R28M1234-AbCdEf	_adb-tls-pairing._tcp.	192.168.1.44:40111
"""


class Discovery(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = mock.patch.object(A, "_STATE", Path(self.tmp.name) / "d.json")
        self.state.start()

    def tearDown(self):
        self.state.stop()
        self.tmp.cleanup()

    def test_mdns_is_parsed(self):
        with mock.patch.object(A, "_run", return_value=(0, MDNS)):
            svc = A.mdns_services()
        self.assertEqual([s["kind"] for s in svc], ["connect", "pairing"])
        self.assertEqual(svc[0]["addr"], "192.168.1.44:37425")

    def test_discover_merges_sources_without_scanning_when_asked(self):
        def run(args, timeout=20, binary=False):
            if args[0] == "devices":
                return 0, "List of devices attached\n192.168.1.50:5555\tdevice\n"
            return 0, MDNS
        with mock.patch.object(A, "_run", side_effect=run):
            found = A.discover(scan=False)
        self.assertEqual([c["how"] for c in found], ["attached", "mdns", "pairing"])

    def test_pair_needs_six_digits_and_finds_the_pairing_port(self):
        self.assertFalse(A.pair("", "12")[0])
        calls = []

        def run(args, timeout=20, binary=False):
            calls.append(args)
            if args[0] == "mdns":
                return 0, MDNS
            return 0, "Successfully paired to 192.168.1.44:40111"
        with mock.patch.object(A, "_run", side_effect=run):
            ok, msg = A.pair("", "482 913")
        self.assertTrue(ok)
        self.assertIn(["pair", "192.168.1.44:40111", "482913"], calls)

    def test_moved_device_is_found_again_by_serial(self):
        A._save({"devices": {"Projeksiyon": {"ip": "192.168.1.10:5555", "serial": "R28M1234"}},
                 "last": "Projeksiyon"})

        def run(args, timeout=20, binary=False):
            if args[0] == "-s" and "get-state" in args:
                return (0, "device") if args[1] == "192.168.1.44:37425" else (1, "offline")
            if args[0] == "connect":
                return (0, "connected to " + args[1]) if args[1].startswith("192.168.1.44") else (1, "failed")
            if args[0] == "devices":
                return 0, "List of devices attached\n"
            if args[0] == "mdns":
                return 0, MDNS
            if "ro.serialno" in " ".join(args):
                return 0, "R28M1234"
            return 0, "ok"
        with mock.patch.object(A, "_run", side_effect=run), mock.patch.object(A, "_local_subnets", return_value=[]):
            target, key = A._target("projeksiyon")
        self.assertEqual(target, "192.168.1.44:37425")
        self.assertEqual(A.devices()["Projeksiyon"]["ip"], "192.168.1.44:37425")


class FakeAdb:
    def __init__(self):
        self.calls = []

    def press(self, k, dev=""):
        self.calls.append(("key", k))
        return True, "ok"

    def open_app(self, a, dev=""):
        self.calls.append(("app", a))
        return True, f"{a} açıldı."

    def search(self, q, where="youtube", dev=""):
        self.calls.append(("search", q))
        return True, "aranıyor"

    def open_url(self, u, dev=""):
        self.calls.append(("url", u))
        return True, "Açıldı."

    def type_text(self, t, dev="", enter=False):
        self.calls.append(("type", t))
        return True, "Yazıldı."


def agent(script, confirm=None):
    steps = iter(script)
    adb = FakeAdb()
    a = pa.ProjectorAgent("Netflix'te Dune'u aç", look=lambda: (b"img", "image/jpeg"),
                          decide=lambda *a: next(steps), adb=adb, confirm=confirm, settle=lambda: None)
    return a, adb


class Agent(unittest.TestCase):
    def test_drives_the_remote_to_the_goal(self):
        a, adb = agent([{"action": "app", "text": "netflix", "thought": "Netflix'i aç"},
                        {"action": "keys", "keys": ["up", "ok"], "thought": "aramaya git"},
                        {"action": "type", "text": "Dune", "thought": "yaz"},
                        {"action": "keys", "keys": "down, ok", "thought": "ilk sonucu seç"},
                        {"action": "done", "summary": "Dune oynatılıyor."}])
        r = a.run()
        self.assertEqual((r.status, r.summary), ("done", "Dune oynatılıyor."))
        self.assertEqual(adb.calls, [("app", "netflix"), ("key", "up"), ("key", "ok"), ("type", "Dune"),
                                     ("key", "down"), ("key", "ok")])

    def test_renting_needs_ok(self):
        a, adb = agent([{"action": "keys", "keys": ["ok"], "thought": "Kirala düğmesine bas"}],
                       confirm=lambda t, d: False)
        self.assertEqual(a.run().status, "stopped")
        self.assertEqual(adb.calls, [])

    def test_never_types_a_pin(self):
        a, adb = agent([{"action": "type", "text": "1234", "thought": "PIN kodunu gir"}])
        r = a.run()
        self.assertEqual(r.status, "stopped")
        self.assertEqual(adb.calls, [])

    def test_bad_keys_and_unreadable_replies_end_honestly(self):
        a, _ = agent([{"action": "keys", "keys": ["zıpla"]}] * 3)
        self.assertEqual(a.run().status, "failed")
        a, _ = agent([None, {"action": "uç"}, "x"])
        self.assertEqual(a.run().status, "failed")

    def test_screenshot_failure_is_reported(self):
        a = pa.ProjectorAgent("x", look=lambda: (_ for _ in ()).throw(RuntimeError("Projeksiyon bağlanamadı")),
                              decide=lambda *a: None, adb=FakeAdb(), settle=lambda: None)
        r = a.run()
        self.assertEqual(r.status, "failed")
        self.assertIn("bağlanamadı", r.summary)


class Plugin(unittest.TestCase):
    def test_find_and_do_start_in_background(self):
        from plugins import android_device as p
        with mock.patch.object(p.threading, "Thread") as T:
            self.assertIn("arıyorum", p.run({"action": "find"}, player=None))
            self.assertIn("arıyorum", p.run({"action": "setup"}, player=None))     # no IP → search
            self.assertIn("[STARTED]", p.run({"action": "do", "goal": "YouTube aç"}, player=None))
            self.assertIn("6 haneli", p.run({"action": "pair"}, player=None))
        self.assertGreaterEqual(T.call_count, 3)
        self.assertIn("ne yapmamı", p.run({"action": "do"}, player=None))


if __name__ == "__main__":
    unittest.main()


class PointerControl(__import__("unittest").TestCase):
    def test_tap_and_swipe_are_scaled_to_projector_pixels(self):
        from core.projector_agent import ProjectorAgent
        calls = []

        class Fake:
            def tap(self, x, y, dev): calls.append(("tap", round(x), round(y))); return True, "ok"
            def swipe(self, x, y, x2, y2, dev): calls.append(("swipe", round(x), round(y), round(x2), round(y2))); return True, "ok"
            def scroll(self, d, dev): calls.append(("scroll", d)); return True, "ok"
            def show_pointer(self, on, dev): calls.append(("pointer", on)); return True, ""
        plan = iter([{"action": "tap", "x": 480, "y": 270},
                     {"action": "swipe", "x": 100, "y": 100, "x2": 200, "y2": 100},
                     {"action": "scroll", "direction": "down"},
                     {"action": "done", "summary": "tamam"}])
        seen = []

        def decide(goal, image, mime, history, size):
            seen.append(size)
            return next(plan)
        a = ProjectorAgent("x", look=lambda: (b"i", "image/jpeg", {"scale": 0.5, "size": (960, 540)}),
                           decide=decide, adb=Fake(), settle=lambda: None)
        r = a.run()
        self.assertEqual(r.status, "done")
        self.assertIn(("tap", 960, 540), calls)
        self.assertIn(("swipe", 200, 200, 400, 200), calls)
        self.assertIn(("scroll", "down"), calls)
        self.assertEqual(calls[0], ("pointer", True))
        self.assertEqual(calls[-1], ("pointer", False))
        self.assertEqual(seen[0], (960, 540))
