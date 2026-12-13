import pathlib
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]


class AliciInstall(unittest.TestCase):
    def test_install_replaces_old_key_and_enables_accessibility(self):
        from core import adb_control as A
        calls = []

        def run(args, timeout=20, binary=False):
            calls.append(args)
            if args[2] == "install" and len([c for c in calls if c[2] == "install"]) == 1:
                return 1, "Failure [INSTALL_FAILED_UPDATE_INCOMPATIBLE: signatures do not match]"
            return 0, "Success"
        shells = []
        with mock.patch.object(A, "_target", return_value=("1.2.3.4:5555", "")), \
             mock.patch.object(A, "_fetch_alici", return_value=(str(ROOT / "nonexistent.apk"), "")), \
             mock.patch.object(A, "_run", side_effect=run), \
             mock.patch.object(A, "shell", side_effect=lambda c, n="", timeout=20: (shells.append(c), (True, "null"))[1]):
            ok, msg = A.install_receiver()
        self.assertTrue(ok, msg)
        self.assertIn(["-s", "1.2.3.4:5555", "uninstall", A.ALICI_PKG], calls)
        self.assertTrue(any(A.ALICI_A11Y in c for c in shells))
        self.assertTrue(any('WRITE_SECURE_SETTINGS' in c for c in shells))

    def test_phone_offers_only_friday_and_jarvis_voices(self):
        html = (ROOT / "web/index.html").read_text(encoding="utf-8")
        sel = html.split('id="f-voice"', 1)[1].split("</select>", 1)[0]
        self.assertEqual(sorted(__import__("re").findall(r'value="(\w+)"', sel)), ["Aoede", "Charon"])

    def test_iphone_button_does_not_download_apk_to_phone(self):
        js = (ROOT / "web/app.js").read_text(encoding="utf-8")
        self.assertIn("install_receiver", js)
        self.assertTrue((ROOT / "web/alici/index.html").is_file())
