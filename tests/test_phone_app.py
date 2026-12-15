"""FRIDAY on the Android phone, one brain with the laptop: the laptop's phone_control tool, the
audit row that reads the phone's heartbeat, and the phone page (web/android.js) in a real browser."""
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import function_tests as ft          # noqa: E402
from plugins import phone_control              # noqa: E402

NOW = "2026-12-14T20:00:00Z"
APP_PHONE = {"id": "wAnd", "name": "Telefonum", "kind": "phone", "seen": NOW,
             "caps": ["mic", "android_app", "calls", "sms", "notifications_read", "phone_agent", "wake_word", "background"]}
WEB_PHONE = {"id": "wWeb", "name": "iPhone", "kind": "phone", "seen": NOW, "caps": ["mic", "speaker"]}


def hub(devs, online=True):
    sent = []
    p = [mock.patch("core.sync_hub.devices", return_value=devs),
         mock.patch("core.sync_hub.device_online", return_value=online),
         mock.patch("core.sync_hub.send_to_device", side_effect=lambda n, c: (sent.append((n, c)) or (True, f"{n} cihazına gönderiyorum.")))]
    return p, sent


class PhoneControl(unittest.TestCase):
    def run_with(self, devs, params, online=True):
        patches, sent = hub(devs, online)
        for x in patches:
            x.start()
        try:
            return phone_control.run(params), sent
        finally:
            for x in patches:
                x.stop()

    def test_no_phone_says_how_to_set_it_up(self):
        r, sent = self.run_with([], {"action": "call", "who": "annem"})
        self.assertIn("APK", r)
        self.assertEqual(sent, [])

    def test_a_browser_phone_cannot_call(self):
        r, sent = self.run_with([WEB_PHONE], {"action": "call", "who": "annem"})
        self.assertIn("uygulamasını", r)
        self.assertEqual(sent, [])

    def test_call_goes_to_the_app_phone(self):
        r, sent = self.run_with([WEB_PHONE, APP_PHONE], {"action": "call", "who": "annem"})
        self.assertEqual(sent[0][0], "Telefonum")
        self.assertEqual(sent[0][1]["kind"], "phone")
        self.assertEqual((sent[0][1]["op"], sent[0][1]["who"]), ("call", "annem"))
        self.assertIn("Sonucu telefon", r)

    def test_a_message_is_never_sent_confirmed_from_the_laptop(self):
        r, sent = self.run_with([APP_PHONE], {"action": "reply", "who": "Annem", "text": "Geliyorum", "app": "whatsapp"})
        self.assertNotIn("confirmed", sent[0][1])
        self.assertIn("soracak", r)

    def test_do_needs_a_goal_and_carries_it(self):
        r, sent = self.run_with([APP_PHONE], {"action": "do"})
        self.assertEqual(sent, [])
        r, sent = self.run_with([APP_PHONE], {"action": "do", "goal": "YouTube'da lofi aç"})
        self.assertEqual(sent[0][1]["goal"], "YouTube'da lofi aç")

    def test_unknown_action(self):
        r, sent = self.run_with([APP_PHONE], {"action": "format"})
        self.assertIn("yapamıyorum", r)
        self.assertEqual(sent, [])


class RingPhone(unittest.TestCase):
    """"FRIDAY arıyor" from the laptop: on request, and by itself when a long job ends while the user is away."""

    def setUp(self):
        from core import sync_hub
        self.hub = sync_hub
        self.queued = []
        self.p = [mock.patch.object(sync_hub, "settings", return_value={"gist_id": "g"}),
                  mock.patch.object(sync_hub, "devices", return_value=[WEB_PHONE, APP_PHONE]),
                  mock.patch.object(sync_hub, "device_online", return_value=True),
                  mock.patch.object(sync_hub, "_queue_to", side_effect=lambda d, c: self.queued.append((d, c)))]
        for x in self.p:
            x.start()

    def tearDown(self):
        for x in self.p:
            x.stop()

    def test_ring_goes_to_the_app_phone(self):
        ok, msg = self.hub.ring_phone("Toplantı", minutes=20)
        self.assertTrue(ok)
        self.assertEqual(self.queued[0][0], "wAnd")
        self.assertEqual({k: self.queued[0][1][k] for k in ("kind", "op", "reason", "minutes", "reply")},
                         {"kind": "phone", "op": "ring", "reason": "Toplantı", "minutes": 20.0, "reply": False})

    def test_done_rings_only_when_away(self):
        with mock.patch("core.away.input_idle_seconds", return_value=30):
            self.assertEqual(self.hub.call_when_done("Rapor", "x"), "")
        with mock.patch("core.away.input_idle_seconds", return_value=None):
            self.assertEqual(self.hub.call_when_done("Rapor", "x"), "")
        self.assertEqual(self.queued, [])
        with mock.patch("core.away.input_idle_seconds", return_value=600):
            self.assertEqual(self.hub.call_when_done("Rapor", "x"), "Telefonum")
        self.assertEqual(self.queued[0][1]["reason"], "İş bitti: Rapor")

    def test_done_can_be_switched_off(self):
        with mock.patch.object(self.hub, "settings", return_value={"gist_id": "g", "call_when_done": False}), \
             mock.patch("core.away.input_idle_seconds", return_value=600):
            self.assertEqual(self.hub.call_when_done("Rapor"), "")
        self.assertEqual(self.queued, [])

    def test_the_tool(self):
        r = phone_control.run({"action": "ring", "text": "Kalk", "minutes": 10})
        self.assertIn("10 dakika sonra", r)
        self.assertEqual(self.queued[-1][1]["reason"], "Kalk")
        with mock.patch.object(self.hub, "save_settings") as save:
            phone_control.run({"action": "auto_call_off"})
            save.assert_called_with(call_when_done=False)

    def test_no_app_phone_says_so(self):
        with mock.patch.object(self.hub, "devices", return_value=[WEB_PHONE]):
            ok, msg = self.hub.ring_phone("x")
        self.assertFalse(ok)
        self.assertIn("APK", msg)


class AuditRow(unittest.TestCase):
    def row(self, devs, online=True):
        patches, sent = hub(devs, online)
        for x in patches:
            x.start()
        try:
            return ft.t_phone_app(), sent
        finally:
            for x in patches:
                x.stop()

    def test_statuses(self):
        self.assertEqual(self.row([])[0][0], ft.SKIP)
        self.assertEqual(self.row([WEB_PHONE])[0][0], ft.WARN)
        self.assertEqual(self.row([APP_PHONE], online=False)[0][0], ft.WARN)
        (status, detail, fix), sent = self.row([APP_PHONE])
        self.assertEqual(status, ft.OK)
        self.assertEqual(sent, [], "the audit must not send the phone anything")
        partial = dict(APP_PHONE, caps=["android_app", "calls"])
        status, detail, fix = self.row([partial])[0]
        self.assertEqual(status, ft.WARN)
        self.assertIn("bildirim erişimi", detail)
        self.assertIn("Kısıtlı ayarlara izin ver", fix)

    def test_the_row_is_in_the_audit(self):
        rows = {t: a for t, a, _ in ft.tests()}
        self.assertEqual(rows["Telefondaki FRIDAY uygulaması"], "Tek beyin ve cihazlar")


class AndroidSources(unittest.TestCase):
    """The Android side can only be built in CI (no Android SDK here); these catch the wiring."""
    SRC = ROOT / "android-receiver/app/src/main"

    def test_manifest_declares_every_new_part(self):
        m = (self.SRC / "AndroidManifest.xml").read_text(encoding="utf-8")
        for part in (".FridayActivity", ".PhoneService", ".Notifs", ".CallScreen", ".RingReceiver", "USE_FULL_SCREEN_INTENT", "BIND_NOTIFICATION_LISTENER_SERVICE",
                     'foregroundServiceType="microphone"', "android.permission.CALL_PHONE",
                     "android.permission.ANSWER_PHONE_CALLS", "android.permission.READ_CONTACTS",
                     "android.permission.SEND_SMS", "android.permission.RECORD_AUDIO"):
            self.assertIn(part, m, part)

    def test_every_class_named_in_java_exists(self):
        java = self.SRC / "java/com/aether/alici"
        names = {p.stem for p in java.glob("*.java")}
        for cls in ("FridayActivity", "Bridge", "PhoneService", "Notifs", "Phone", "CallFlow", "Announcer", "Wake", "Hub", "DeviceOps",
                    "Ring", "RingReceiver", "CallScreen"):
            self.assertIn(cls, names)
        text = "\n".join(p.read_text(encoding="utf-8") for p in java.glob("*.java"))
        for used in set(re.findall(r"\b(Hub|Phone|Notifs|CallFlow|Announcer|Wake|DeviceOps|PhoneService|FridayActivity|Ring|CallScreen)\.[a-zA-Z]+", text)):
            self.assertIn(used, names)

    def test_bridge_methods_used_by_the_page_exist(self):
        bridge = (self.SRC / "java/com/aether/alici/Bridge.java").read_text(encoding="utf-8")
        exposed = set(re.findall(r'case "(\w+)":', bridge.split("public String call(", 1)[1].split("default:", 1)[0]))
        page = (ROOT / "web/android.js").read_text(encoding="utf-8")
        used = set(re.findall(r"\bA\.(\w+)\(", page))
        self.assertTrue(used, "android.js calls the bridge")
        self.assertEqual(used - exposed, set())

    def test_only_the_secret_gated_door_is_exposed(self):
        """Android puts a JS interface into every frame (iframes, foreign pages): only hello()
        and the secret-checked call() may be reachable from JavaScript."""
        bridge = (self.SRC / "java/com/aether/alici/Bridge.java").read_text(encoding="utf-8")
        self.assertEqual(sorted(re.findall(r"@JavascriptInterface public[\w ]* (\w+)\(", bridge)), ["call", "hello"])
        self.assertIn('if (!allowed(n)) return "__refused__";', bridge)
        self.assertIn("if (issued || !trustedTop) return \"\";", bridge)
        act = (self.SRC / "java/com/aether/alici/FridayActivity.java").read_text(encoding="utf-8")
        self.assertIn("bridge.pageStarted(url)", act)
        self.assertNotIn('startsWith("https://api.")', act)
        self.assertNotIn('startsWith("data:")', act)

    def test_messages_to_others_need_the_users_own_press(self):
        page = (ROOT / "web/android.js").read_text(encoding="utf-8")
        self.assertNotIn("a.confirmed", page)
        self.assertIn("askThen('SMS gönderilsin mi?'", page)
        self.assertIn("askThen('Mesaj gönderilsin mi?'", page)
        bridge = (self.SRC / "java/com/aether/alici/Bridge.java").read_text(encoding="utf-8")
        self.assertIn('confirmSend("SMS gönderilsin mi?"', bridge)
        self.assertIn('confirmSend("Mesaj gönderilsin mi?"', bridge)

    def test_the_page_loads_the_module_everywhere(self):
        self.assertIn('<script src="android.js"></script>', (ROOT / "web/index.html").read_text(encoding="utf-8"))
        self.assertIn("'android'", (ROOT / "web/sw.js").read_text(encoding="utf-8"))
        self.assertIn("'android'", (ROOT / "web/denetim.html").read_text(encoding="utf-8"))


CHROME = next((c for c in ("/usr/bin/google-chrome", shutil.which("google-chrome") or "", shutil.which("chromium") or "")
               if c and os.path.exists(c)), "")


@unittest.skipUnless(CHROME, "Chrome yok")
class PhonePage(unittest.TestCase):
    def test_android_page_with_a_fake_phone(self):
        try:
            import playwright  # noqa: F401
        except ImportError:
            self.skipTest("playwright yok")
        r = subprocess.run([sys.executable, str(ROOT / "tools/verify_android_web.py")], capture_output=True, text=True, timeout=170)
        self.assertIn("PASS", r.stdout, r.stdout[-1500:] + r.stderr[-1500:])


if __name__ == "__main__":
    unittest.main()
