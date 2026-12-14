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
        self.assertIn("APK", r.replace("aether-alici.apk", "APK"))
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
        for part in (".FridayActivity", ".PhoneService", ".Notifs", "BIND_NOTIFICATION_LISTENER_SERVICE",
                     'foregroundServiceType="microphone"', "android.permission.CALL_PHONE",
                     "android.permission.ANSWER_PHONE_CALLS", "android.permission.READ_CONTACTS",
                     "android.permission.SEND_SMS", "android.permission.RECORD_AUDIO"):
            self.assertIn(part, m, part)

    def test_every_class_named_in_java_exists(self):
        java = self.SRC / "java/com/aether/alici"
        names = {p.stem for p in java.glob("*.java")}
        for cls in ("FridayActivity", "Bridge", "PhoneService", "Notifs", "Phone", "CallFlow", "Announcer", "Wake", "Hub", "DeviceOps"):
            self.assertIn(cls, names)
        text = "\n".join(p.read_text(encoding="utf-8") for p in java.glob("*.java"))
        for used in set(re.findall(r"\b(Hub|Phone|Notifs|CallFlow|Announcer|Wake|DeviceOps|PhoneService|FridayActivity)\.[a-zA-Z]+", text)):
            self.assertIn(used, names)

    def test_bridge_methods_used_by_the_page_exist(self):
        bridge = (self.SRC / "java/com/aether/alici/Bridge.java").read_text(encoding="utf-8")
        exposed = set(re.findall(r"@JavascriptInterface public \w+ (\w+)\(", bridge))
        page = (ROOT / "web/android.js").read_text(encoding="utf-8")
        used = set(re.findall(r"\bA\.(\w+)\(", page))
        self.assertTrue(used, "android.js calls the bridge")
        self.assertEqual(used - exposed, set())

    def test_messages_to_others_need_a_yes(self):
        page = (ROOT / "web/android.js").read_text(encoding="utf-8")
        self.assertIn("a.confirmed ? (settle(a), run({ op: 'sms'", page)
        self.assertIn("a.confirmed ? (settle(a), run({ op: 'reply'", page)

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
