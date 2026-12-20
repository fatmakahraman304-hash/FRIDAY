"""Static security regression checks for the Android receiver."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def source(path):
    return (ROOT / path).read_text(encoding="utf-8")


class AndroidCredentialSecurity(unittest.TestCase):
    def test_github_token_uses_android_keystore_and_migrates_plaintext(self):
        store = source("android-receiver/app/src/main/java/com/aether/alici/ReceiverTokenStore.java")
        main = source("android-receiver/app/src/main/java/com/aether/alici/MainActivity.java")
        service = source("android-receiver/app/src/main/java/com/aether/alici/ReceiverService.java")

        self.assertIn('"AndroidKeyStore"', store)
        self.assertIn('"AES/GCM/NoPadding"', store)
        self.assertIn("KeyGenParameterSpec", store)
        self.assertIn("remove(LEGACY_KEY)", store)
        self.assertIn("ReceiverTokenStore.save(this", main)
        self.assertNotIn('.putString("tok"', main)
        self.assertIn("ReceiverTokenStore.getToken", service)
        self.assertNotIn('.getString("tok"', service)

    def test_webview_capability_is_injected_into_the_main_frame_only(self):
        bridge = source("android-receiver/app/src/main/java/com/aether/alici/Bridge.java")
        activity = source("android-receiver/app/src/main/java/com/aether/alici/FridayActivity.java")
        page = source("web/android.js")

        self.assertIn("pageNonceScript", bridge)
        self.assertNotIn("hello()", bridge)
        self.assertIn("onPageCommitVisible", activity)
        self.assertIn("evaluateJavascript(script", activity)
        self.assertIn("window.__FRIDAY_ANDROID_NONCE", page)
        self.assertNotIn("native.hello()", page)
        self.assertIn("MessageDigest.isEqual", bridge)

    def test_webview_disables_local_content_and_rejects_foreign_permissions(self):
        activity = source("android-receiver/app/src/main/java/com/aether/alici/FridayActivity.java")
        self.assertIn("setAllowFileAccess(false)", activity)
        self.assertIn("setAllowContentAccess(false)", activity)
        self.assertIn("MIXED_CONTENT_NEVER_ALLOW", activity)
        self.assertIn("Bridge.trustedOrigin(r.getOrigin())", activity)


if __name__ == "__main__":
    unittest.main()
