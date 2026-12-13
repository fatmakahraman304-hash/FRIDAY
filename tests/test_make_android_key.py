"""tools/make_android_key.py: a new signing key, outside the project, never overwritten."""
import base64
import hashlib
import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@unittest.skipUnless(importlib.util.find_spec("cryptography"), "cryptography not installed")
class MakeKey(unittest.TestCase):
    def test_key_values_and_no_overwrite(self):
        spec = importlib.util.spec_from_file_location("mk", ROOT / "tools" / "make_android_key.py")
        mk = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mk)
        with tempfile.TemporaryDirectory() as d:
            out = mk.make(Path(d) / "FRIDAY-imza")
            from cryptography.hazmat.primitives.serialization import pkcs12, Encoding
            blob = base64.b64decode(out["FRIDAY_ANDROID_KEYSTORE_BASE64"])
            key, cert, _ = pkcs12.load_key_and_certificates(blob, out["FRIDAY_ANDROID_STORE_PASSWORD"].encode())
            self.assertEqual(hashlib.sha256(cert.public_bytes(Encoding.DER)).hexdigest(),
                             out["FRIDAY_ANDROID_CERT_SHA256"])
            self.assertEqual(out["FRIDAY_ANDROID_KEY_ALIAS"], "friday-alici")
            self.assertNotEqual(out["FRIDAY_ANDROID_CERT_SHA256"],
                                "f7283e63fa679c4c414c6fac84e78b9527bd3dcd9b5db6dc972b2e479f811b72")
            with self.assertRaises(SystemExit):
                mk.make(Path(d) / "FRIDAY-imza")          # an existing key is never replaced


if __name__ == "__main__":
    unittest.main()
