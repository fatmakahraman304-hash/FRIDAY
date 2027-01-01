import pathlib
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]


class AliciInstall(unittest.TestCase):
    def test_install_replaces_old_key_and_enables_accessibility(self):
        self._install(verified=True)

    def test_unverified_apk_never_removes_a_differently_signed_install(self):
        from core import adb_control as A
        calls = []

        def run(args, timeout=20, binary=False):
            calls.append(args)
            return 1, "Failure [INSTALL_FAILED_UPDATE_INCOMPATIBLE: signatures do not match]"
        with mock.patch.object(A, "_target", return_value=("1.2.3.4:5555", "")), \
             mock.patch.object(A, "_fetch_alici", return_value=(str(ROOT / "nonexistent.apk"), "", False)), \
             mock.patch.object(A, "_run", side_effect=run):
            ok, msg = A.install_receiver()
        self.assertFalse(ok)
        self.assertNotIn(["-s", "1.2.3.4:5555", "uninstall", A.ALICI_PKG], calls)
        self.assertIn("silip değiştirmiyorum", msg)

    def test_the_app_before_this_one_is_not_put_on(self):
        import io
        import zipfile
        from core import adb_control as A

        def apk(package, way):
            out = io.BytesIO()
            with zipfile.ZipFile(out, "w") as z:
                z.writestr("AndroidManifest.xml", b"\x03\x00\x08\x00" + package.encode(way))
                z.writestr("classes.dex", b"x" * 60_000)
            return out.getvalue()
        for package, way, fine in ((A.ALICI_PKG, "utf-16-le", True), (A.ALICI_PKG, "utf-8", True), ("com.onceki.alici", "utf-16-le", False)):
            with mock.patch.object(A, "_download", return_value=apk(package, way)), mock.patch.object(A, "_verify_alici", return_value=(True, "")):
                path, why, _verified = A._fetch_alici()
            self.assertEqual(bool(path), fine, why)
            if path:
                pathlib.Path(path).unlink()
            else:
                self.assertIn("onay", why)
        self.assertFalse(A._is_this_app(b"PK-not-a-zip"))

    def _install(self, verified):
        from core import adb_control as A
        calls = []

        def run(args, timeout=20, binary=False):
            calls.append(args)
            if args[2] == "install" and len([c for c in calls if c[2] == "install"]) == 1:
                return 1, "Failure [INSTALL_FAILED_UPDATE_INCOMPATIBLE: signatures do not match]"
            return 0, "Success"
        shells = []
        with mock.patch.object(A, "_target", return_value=("1.2.3.4:5555", "")), \
             mock.patch.object(A, "_fetch_alici", return_value=(str(ROOT / "nonexistent.apk"), "", verified)), \
             mock.patch.object(A, "_run", side_effect=run), \
             mock.patch("core.projector_link.repair", return_value=(True, "Projeksiyon hazır.")) as tied, \
             mock.patch.object(A, "shell", side_effect=lambda c, n="", timeout=20: (shells.append(c), (
                 True, f"package:{A.ALICI_PKG}\r\npackage:com.onceki.alici\r\npackage:com.other.alicilar" if c.startswith("pm list") else "null"))[1]):
            ok, msg = A.install_receiver()
        self.assertTrue(ok, msg)
        tied.assert_called_once()                                        # and tied to the phone without being asked
        gone = [c[3] for c in calls if c[2] == "uninstall" and c[3] != A.ALICI_PKG]
        self.assertEqual(gone, ["com.onceki.alici"])                     # one Alıcı on a device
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


class AutoUpdate(__import__("unittest").TestCase):
    def test_updates_only_when_published_is_newer_and_does_not_cover_the_screen(self):
        from unittest import mock
        from core import adb_control as A
        with mock.patch.object(A, "resolve", return_value=("p", {"ip": "1"})), \
             mock.patch.object(A, "_target", return_value=("1:5555", "")), \
             mock.patch.object(A, "receiver_versions", return_value=(30, 31)), \
             mock.patch.object(A, "install_receiver", return_value=(True, "ok")) as inst:
            self.assertIn("30 → 31", A.auto_update_receiver())
            inst.assert_called_once_with("", launch=False, replace=False)
        with mock.patch.object(A, "resolve", return_value=("p", {"ip": "1"})), \
             mock.patch.object(A, "_target", return_value=("1:5555", "")), \
             mock.patch.object(A, "receiver_versions", return_value=(31, 31)), \
             mock.patch.object(A, "install_receiver") as inst:
            self.assertEqual(A.auto_update_receiver(), "")
            inst.assert_not_called()

    def test_release_carries_the_version_number(self):
        import pathlib
        wf = (pathlib.Path(__file__).resolve().parents[1] / ".github/workflows/android-receiver.yml").read_text(encoding="utf-8")
        self.assertIn("alici-version.txt", wf)
