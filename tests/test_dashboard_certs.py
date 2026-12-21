"""The first HTTPS certificate is made and reported as made (it used to fail on a typo after writing)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock


class FirstCertificate(unittest.TestCase):
    def test_generated_certificate_counts_as_success(self):
        try:
            import cryptography  # noqa: F401
        except ImportError:
            self.skipTest("cryptography yok")
        from dashboard import server
        d = Path(tempfile.mkdtemp())
        with mock.patch.object(server, "_cert_paths", return_value=(d / "c" / "key.pem", d / "c" / "cert.pem")):
            self.assertTrue(server._ensure_certs())
        self.assertTrue((d / "c" / "cert.pem").exists())


if __name__ == "__main__":
    unittest.main()
