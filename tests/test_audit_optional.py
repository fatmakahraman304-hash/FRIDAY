"""System audit: renamed repo web address, optional features are warnings."""
import json
import unittest
from unittest import mock

from core import system_audit as sa


class Web(unittest.TestCase):
    def test_renamed_repo_uses_the_published_address_first(self):
        tried = []

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps({"version": "abc123"}).encode()

        def opener(url, timeout=10):
            tried.append(url)
            if "/JARV-S/" not in url:
                raise OSError("Not Found")
            return Resp()
        with mock.patch.object(sa, "_git", side_effect=lambda *a: {
                ("config", "--get", "remote.origin.url"): "https://github.com/fatmakahraman304-hash/MARK-LVII.git",
                ("rev-parse", "HEAD"): "abc123def"}[a]), \
                mock.patch("urllib.request.urlopen", side_effect=opener):
            result = sa.wish_web()
        self.assertEqual(result["status"] if isinstance(result, dict) else result[0], sa.OK)
        self.assertIn("/JARV-S/", tried[0])


class Optional(unittest.TestCase):
    def test_no_projector_is_a_warning(self):
        with mock.patch("core.adb_control.adb_path", return_value=""), \
                mock.patch("core.adb_control.devices", return_value={}):
            r = sa.wish_projector()
        self.assertEqual(r["status"] if isinstance(r, dict) else r[0], sa.WARN)

    def test_missing_hf_key_is_a_warning(self):
        with mock.patch("core.holo_model.check",
                        return_value=(sa.FAIL, "Hugging Face anahtarı FRIDAY'da kayıtlı değil")):
            r = sa.wish_realistic_3d()
        self.assertEqual(r["status"] if isinstance(r, dict) else r[0], sa.WARN)


if __name__ == "__main__":
    unittest.main()
