"""FRIDAY Alıcı (android-receiver/): the files it shares with the other
devices must match what web/app.js and core/sync_hub.py use."""
import re
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "android-receiver" / "app" / "src" / "main"


class AliciTest(unittest.TestCase):
    def java(self, name):
        return (SRC / "java" / "com" / "aether" / "alici" / name).read_text(encoding="utf-8")

    def test_same_files_and_commands_as_the_web(self):
        svc = self.java("ReceiverService.java")
        for f in ('"inbox-" + me + ".json"', '"outbox-" + me + ".json"', '"device-" + me + ".json"'):
            self.assertIn(f, svc)
        self.assertIn('.put("kind", "receiver")', svc)
        js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        ops = set(re.findall(r'case "(\w+)":', svc))
        for op in ("key", "app", "url", "search", "type", "look", "wifi", "friday"):
            self.assertIn(op, ops)
        self.assertIn("sendToReceiver(rx, { op", js)
        self.assertIn("aetheralici://setup?s=", js)
        self.assertIn('android:scheme="aetheralici"', (SRC / "AndroidManifest.xml").read_text(encoding="utf-8"))

    def test_receivers_are_not_normal_targets(self):
        from core import sync_hub
        devs = [{"id": "rx1", "name": "Projeksiyon (alıcı)", "kind": "receiver", "seen": sync_hub._now()},
                {"id": "w-p", "name": "Projeksiyon", "kind": "projector", "seen": sync_hub._now()}]
        self.assertEqual(sync_hub.find_device("projeksiyon", devs)["id"], "w-p")

    def test_build_is_an_unsigned_candidate_and_signing_is_protected(self):
        wf = (ROOT / ".github" / "workflows" / "android-receiver.yml").read_text(encoding="utf-8")
        self.assertIn('app-release-unsigned.apk', wf)
        self.assertIn('assembleRelease assembleDebug', wf)
        self.assertIn('environment: android-release', wf)
        self.assertIn('inputs.sign_candidate', wf)
        # Publishing happens only in the protected signing job, after the fingerprint check.
        build, sign = wf.split("\n  sign:", 1)
        self.assertNotIn('gh release upload', build)
        self.assertNotIn('contents: write', build)
        self.assertIn('contents: write', sign)
        self.assertLess(sign.index('tools/android_signing.py'), sign.index('gh release upload alici'))
        self.assertIn('aether-alici.apk', sign)

    def test_nothing_is_signed_before_the_owner_said_so(self):
        """The environment had no reviewer on it: on 26.12.2026 a receiver was signed and published with nobody asked."""
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML yok")
        steps = yaml.safe_load((ROOT / ".github/workflows/android-receiver.yml").read_text(encoding="utf-8"))["jobs"]["sign"]["steps"]
        first = steps[0]["run"]
        self.assertIn("actions/runs/$GITHUB_RUN_ID/approvals", first)
        self.assertIn('select(.state == "approved")', first)
        self.assertIn("exit 1", first)
        self.assertFalse(any("secrets." in str(steps[0].get(k)) for k in ("env", "run")))
        names = [s.get("name") or s["uses"].split("@")[0] for s in steps]
        order = ["actions/setup-python", "Sign and verify with external release key", "Sign the Alıcı manifest", "Publish to the Alıcı download link"]
        self.assertEqual([n for n in names if n in order], order)                  # a half-made release is never put out
        self.assertEqual(steps[-1]["run"].strip().splitlines()[-1].split()[:5], ["gh", "release", "upload", "alici", "out/alici-version.txt"])
        source = yaml.safe_load((ROOT / ".github/workflows/release-sign.yml").read_text(encoding="utf-8"))["jobs"]["sign"]["steps"]
        python = [s["with"]["python-version"] for job in (steps, source) for s in job if "setup-python" in s.get("uses", "")]
        self.assertEqual(python, ["3.13", "3.13"])                                 # the locked packages are for this one


if __name__ == "__main__":
    unittest.main()
