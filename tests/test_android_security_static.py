"""Static security regression checks for the Android receiver."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def source(path):
    return (ROOT / path).read_text(encoding="utf-8")


class AndroidCredentialSecurity(unittest.TestCase):
    def test_github_token_uses_android_keystore_and_migrates_plaintext(self):
        store = source("android-receiver/app/src/main/java/com/friday/alici/ReceiverTokenStore.java")
        main = source("android-receiver/app/src/main/java/com/friday/alici/MainActivity.java")
        service = source("android-receiver/app/src/main/java/com/friday/alici/ReceiverService.java")

        self.assertIn('"AndroidKeyStore"', store)
        self.assertIn('"AES/GCM/NoPadding"', store)
        self.assertIn("KeyGenParameterSpec", store)
        self.assertIn("remove(LEGACY_KEY)", store)
        self.assertIn("ReceiverTokenStore.save(this", main)
        self.assertNotIn('.putString("tok"', main)
        self.assertIn("ReceiverTokenStore.getToken", service)
        self.assertNotIn('.getString("tok"', service)

    def test_the_projector_app_asks_for_nothing_of_a_phone(self):
        """The phone app is gone (December 2026): no microphone, camera, calls, contacts or texts."""
        manifest = source("android-receiver/app/src/main/AndroidManifest.xml")
        for word in ("RECORD_AUDIO", "CAMERA", "CALL_PHONE", "READ_CONTACTS", "READ_CALL_LOG", "SEND_SMS", "NOTIFICATION_LISTENER"):
            self.assertNotIn(word, manifest)

    def test_the_keys_of_the_houses_devices_are_sealed_too(self):
        store = source("android-receiver/app/src/main/java/com/friday/alici/ReceiverTokenStore.java")
        lan = source("android-receiver/app/src/main/java/com/friday/alici/LanRemote.java")
        self.assertIn("putString(HOME_KEY, encrypt(text))", store)
        self.assertNotIn('"home"', lan.replace('"home"}', ""))                 # only over the encrypted ways, never the clear-text local page

    def test_a_phone_taken_along_drives_the_houses_devices_and_nothing_else(self):
        service = source("android-receiver/app/src/main/java/com/friday/alici/ReceiverService.java")
        self.assertIn('if (DeviceOps.isPhone(this) && !"home".equals(op)) return', service)
        self.assertLess(service.index("carry();"), service.index("new LanRemote("))       # no clear-text page on somebody else's network


if __name__ == "__main__":
    unittest.main()
