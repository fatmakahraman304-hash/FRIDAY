"""Update & supply-chain attack tests (manifest v2, keyring, rollback, replay, ZIP, Git, APK).

Every key here is generated for the test and thrown away. Each test is one attack from
docs/update-security.md ("Saldırı testleri") and must end in a refusal with nothing changed.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import struct
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from core import update_security as us
from tools import publisher_keys as pk
from tools import release_package as release
from tests import test_release_package

NOW = int(time.time())


def b64(key):
    return base64.b64encode(us.public_raw(key)).decode()


class Trust(unittest.TestCase):
    """A fresh trust store with one pinned root, one release key and keyring v1."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name) / "trust"
        patcher = patch.object(us, "trust_dir", return_value=self.dir)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.root = Ed25519PrivateKey.generate()
        self.release = Ed25519PrivateKey.generate()
        us.enroll_root(b64(self.root), us.fingerprint(us.public_raw(self.root)))
        self.keyring_bytes = self.ring(1, [self.release])

    def ring(self, version, release_keys, *, signer=None, revoked=(), min_secure=0, next_roots=(),
             expires_days=365, not_after_days=400):
        entries = [pk.release_key_entry(b64(k), not_before=NOW - 100, valid_days=not_after_days)
                   for k in release_keys]
        doc = pk.keyring_doc(version, entries, revoked=revoked, min_secure_version=min_secure,
                             next_roots=[b64(k) for k in next_roots], expires_days=expires_days, now=NOW)
        signers = signer if isinstance(signer, list) else [signer or self.root]
        return us.sign(us.KEYRING, doc, signers)

    def manifest(self, artifact=b"artifact", *, signer=None, version=10, commit="c" * 40, channel="main",
                 recovery=False, now=NOW, expires_days=30, name="friday-source.zip", **extra):
        doc = pk.manifest_doc(artifact, name=name, version=version, commit=commit, channel=channel,
                              recovery=recovery, now=now, expires_days=expires_days)
        doc.update(extra)
        return us.sign(us.MANIFEST, doc, [signer or self.release])

    def check(self, manifest, *, installed=0, last=0, keyring=None, **expect):
        ring = us.verify_keyring(keyring or self.keyring_bytes, NOW)
        return us.verify_manifest(manifest, ring, expect={"channel": "main", **expect},
                                  installed_version=installed, last_timestamp=last, now=NOW)

    def refused(self, fn, *args, **kwargs):
        with self.assertRaises(us.UpdateSecurityError):
            fn(*args, **kwargs)


class AttackTests(Trust):
    def test_01_valid_release_is_accepted(self):
        doc = self.check(self.manifest(b"zip"))
        us.check_artifact(doc, b"zip")
        self.assertEqual(doc["version"], 10)

    def test_02_modified_artifact(self):
        doc = self.check(self.manifest(b"zip"))
        self.refused(us.check_artifact, doc, b"zap")

    def test_03_truncated_or_extended_artifact(self):
        doc = self.check(self.manifest(b"zipzip"))
        self.refused(us.check_artifact, doc, b"zipzi")
        self.refused(us.check_artifact, doc, b"zipzip!")

    def test_04_modified_manifest_field_breaks_signature(self):
        env = json.loads(self.manifest())
        env["signed"]["artifact"]["sha256"] = hashlib.sha256(b"evil").hexdigest()
        self.refused(self.check, us.canonical(env))

    def test_05_attacker_key_not_in_keyring(self):
        self.refused(self.check, self.manifest(signer=Ed25519PrivateKey.generate()))

    def test_06_keyring_signed_by_attacker_root(self):
        evil = Ed25519PrivateKey.generate()
        ring = self.ring(2, [evil], signer=evil)          # carries its own "trusted" key
        self.refused(us.verify_keyring, ring, NOW)

    def test_07_update_cannot_bring_its_own_key(self):
        evil = Ed25519PrivateKey.generate()
        env = json.loads(self.manifest(signer=evil))
        env["signed"]["key_id"] = us.key_id(us.public_raw(evil))
        env["signed"]["public_key"] = b64(evil)            # unknown field + self-asserted key
        self.refused(self.check, us.canonical(env))

    def test_08_revoked_release_key(self):
        kid = us.key_id(us.public_raw(self.release))
        ring = self.ring(2, [self.release], revoked=[kid])
        self.refused(self.check, self.manifest(), keyring=ring)

    def test_09_expired_release_key(self):
        ring = self.ring(1, [self.release], not_after_days=0)
        doc = us.verify_keyring(ring, NOW + 10 ** 6)
        self.assertEqual(us.release_keys(doc, NOW + 10 ** 6), {})

    def test_10_expired_keyring(self):
        self.refused(us.verify_keyring, self.ring(1, [self.release], expires_days=0), NOW + 5)

    def test_11_expired_manifest(self):
        self.refused(self.check, self.manifest(now=NOW - 40 * 86400))

    def test_12_keyring_rollback_after_revocation(self):
        kid = us.key_id(us.public_raw(self.release))
        newer = us.verify_keyring(self.ring(3, [self.release], revoked=[kid]), NOW)
        us.accept_keyring(newer)
        self.refused(us.verify_keyring, self.keyring_bytes, NOW)   # old v1 still validly signed

    def test_13_version_downgrade(self):
        self.refused(self.check, self.manifest(version=9), installed=10)

    def test_14_same_version_replay(self):
        self.refused(self.check, self.manifest(version=10), installed=10)

    def test_15_older_timestamp_replay(self):
        self.refused(self.check, self.manifest(version=11, now=NOW - 3600), installed=10, last=NOW)

    def test_16_future_dated_manifest(self):
        self.refused(self.check, self.manifest(now=NOW + 86400))

    def test_17_wrong_channel(self):
        self.refused(self.check, self.manifest(channel="beta"))

    def test_18_wrong_product(self):
        self.refused(self.check, self.manifest(product="OTHER"))

    def test_19_wrong_platform_and_architecture(self):
        self.refused(self.check, self.manifest(platform="windows"), platform="any")
        self.refused(self.check, self.manifest(architecture="arm64"), architecture="any")

    def test_20_signed_for_another_commit(self):
        self.refused(self.check, self.manifest(commit="d" * 40), source_commit="c" * 40)

    def test_21_duplicate_json_keys(self):
        raw = self.manifest().decode()
        dup = raw.replace('"signed":{', '"signed":{"channel":"evil",', 1)
        self.assertNotEqual(dup, raw)
        self.refused(self.check, dup.encode())

    def test_22_float_and_nan_values(self):
        raw = self.manifest().decode().replace('"version":10', '"version":10.0')
        self.refused(self.check, raw.encode())
        self.refused(us.loads_strict, b'{"a":NaN}')

    def test_23_recovery_signed_by_release_key_is_refused(self):
        self.refused(self.check, self.manifest(version=5, recovery=True), installed=10)

    def test_24_root_signed_recovery_allows_controlled_downgrade_only(self):
        doc = self.check(self.manifest(version=5, recovery=True, signer=self.root), installed=10)
        self.assertTrue(doc["recovery"])
        ring = self.ring(2, [self.release], min_secure=7)
        self.refused(self.check, self.manifest(version=5, recovery=True, signer=self.root),
                     installed=10, keyring=ring)

    def test_25_min_secure_version_blocks_bad_release(self):
        ring = self.ring(2, [self.release], min_secure=20)
        self.refused(self.check, self.manifest(version=15), keyring=ring)

    def test_26_root_rotation(self):
        new_root = Ed25519PrivateKey.generate()
        # the new root must prove itself by signing the rotation keyring too (audit M-2)
        self.refused(us.verify_keyring, self.ring(2, [self.release], next_roots=[new_root]), NOW)
        ring = us.verify_keyring(self.ring(2, [self.release], next_roots=[new_root], signer=[self.root, new_root]), NOW)
        us.accept_keyring(ring)
        self.assertEqual(set(us.roots()), {us.key_id(us.public_raw(new_root))})
        self.refused(us.verify_keyring, self.ring(3, [self.release]), NOW)      # old root retired
        us.verify_keyring(self.ring(3, [self.release], signer=new_root), NOW)

    def test_26b_offline_computer_follows_a_rotation_it_missed(self):
        new_root = Ed25519PrivateKey.generate()
        # never saw v2; v3 is signed by both roots and still names the next root (transition)
        v3 = self.ring(3, [self.release], next_roots=[new_root], signer=[self.root, new_root])
        us.accept_keyring(us.verify_keyring(v3, NOW))
        self.assertEqual(set(us.roots()), {us.key_id(us.public_raw(new_root))})
        us.verify_keyring(self.ring(4, [self.release], signer=new_root), NOW)

    def test_26c_enrolment_records_the_installed_version(self):
        (self.dir / "roots.json").unlink(); (self.dir / "state.json").unlink()
        us.enroll_root(b64(self.root), us.fingerprint(us.public_raw(self.root)), installed_version=900)
        self.assertEqual(us.state()["installed_version"], 900)
        self.refused(self.check, self.manifest(version=500), installed=us.state()["installed_version"])

    def test_26d_hostile_input_ends_in_one_kind_of_refusal(self):
        import random
        good = self.manifest()
        rnd = random.Random(7)
        for i in range(400):
            b = bytearray(good)
            for _ in range(3):
                b[rnd.randrange(len(b))] = rnd.randrange(256)
            try:
                self.check(bytes(b))
            except us.UpdateSecurityError:
                pass
        env = {"signed": {"type": us.MANIFEST}, "signatures": [{"key_id": ["x"], "sig": "AA=="}]}
        self.refused(us.verify_envelope, us.MANIFEST, json.dumps(env).encode(), {})
        self.refused(us.loads_strict, b"[" * 100000)
        from tests.test_update_security import fake_apk
        apk = fake_apk(b"cert")
        eocd = apk.rfind(b"PK\x05\x06")
        for i in range(400):
            b = bytearray(apk)
            for _ in range(3):
                b[rnd.randrange(eocd - 200, eocd)] = rnd.randrange(256)
            try:
                us.apk_signer_certs(bytes(b))
            except us.UpdateSecurityError:
                pass

    def test_26e_lost_or_damaged_state_is_refused_not_reset(self):
        (self.dir / "state.json").unlink()
        self.refused(us.state)
        self.assertTrue(us.status()["problem"])
        (self.dir / "state.json").write_text('{"installed_version": "abc"}')
        self.refused(us.state)

    def test_26f_roles_must_be_a_list(self):
        doc = pk.keyring_doc(2, [dict(pk.release_key_entry(b64(self.release), not_before=NOW - 100))], now=NOW)
        doc["keys"][0]["roles"] = "xreleasex"
        ring = us.verify_keyring(us.sign(us.KEYRING, doc, [self.root]), NOW)
        self.assertEqual(us.release_keys(ring, NOW), {})

    def test_27_damaged_or_linked_trust_store_fails_closed(self):
        (self.dir / "roots.json").write_text('{"roots": [{"key_id": "x", "public_key": "AAAA"}]}')
        self.assertTrue(us.enrolled())
        self.assertTrue(us.status()["enforced"])
        self.refused(us.roots)

    def test_28_enrollment_needs_the_owner_fingerprint(self):
        other = Ed25519PrivateKey.generate()
        self.refused(us.enroll_root, b64(other), "0" * 64)
        self.assertNotIn(us.key_id(us.public_raw(other)), us.roots())

    def test_29_missing_or_garbled_signatures(self):
        env = json.loads(self.manifest())
        for sigs in ([], [{"key_id": env["signatures"][0]["key_id"], "sig": "!!"}],
                     [{"key_id": env["signatures"][0]["key_id"], "sig": base64.b64encode(b"x" * 64).decode()}]):
            env["signatures"] = sigs
            with self.subTest(sigs=sigs):
                self.refused(self.check, us.canonical(env))

    def test_30_keyring_is_not_a_manifest(self):
        self.refused(self.check, self.keyring_bytes)

    def test_31_publisher_tool_round_trip(self):
        art = Path(self.tmp.name) / "a.zip"
        art.write_bytes(b"zip-bytes")
        key = Path(self.tmp.name) / "release.pem"
        pk.save_private(self.release, key, None)
        ring = Path(self.tmp.name) / "ring.json"
        ring.write_bytes(self.keyring_bytes)
        out = Path(self.tmp.name) / "m.json"
        pk.main(["sign-release", "--key", str(key), "--artifact", str(art), "--name", "friday-source.zip",
                 "--version", "4", "--commit", "e" * 40, "--out", str(out)])
        pk.main(["verify", "--root", b64(self.root), "--keyring", str(ring), "--manifest", str(out),
                 "--artifact", str(art)])
        art.write_bytes(b"zip-bytez")
        with self.assertRaises(SystemExit):
            pk.main(["verify", "--root", b64(self.root), "--keyring", str(ring), "--manifest", str(out),
                     "--artifact", str(art)])
        with self.assertRaises(FileExistsError):
            pk.save_private(self.release, key, None)        # never overwrites a key file

    def test_32_init_refuses_a_folder_inside_the_repository(self):
        with self.assertRaises(SystemExit):
            pk.main(["init", "--out", str(Path(release.__file__).resolve().parents[1] / "keys")])


def fake_apk(cert: bytes) -> bytes:
    """A ZIP with an APK Signing Block (v2) whose one signer carries `cert`."""
    def seq(b):
        return struct.pack("<I", len(b)) + b
    signed = seq(b"") + seq(seq(cert)) + seq(b"")
    signer = seq(signed) + seq(b"") + seq(b"")
    value = seq(seq(signer))
    pair = struct.pack("<QI", len(value) + 4, 0x7109871A) + value
    size = len(pair) + 8 + 16
    block = struct.pack("<Q", size) + pair + struct.pack("<Q", size) + b"APK Sig Block 42"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("AndroidManifest.xml", b"x" * 60000)
    data = buf.getvalue()
    eocd = data.rfind(b"PK\x05\x06")
    cd = struct.unpack_from("<I", data, eocd + 16)[0]
    out = data[:cd] + block + data[cd:]
    eocd += len(block)
    return out[:eocd + 16] + struct.pack("<I", cd + len(block)) + out[eocd + 20:]


class ApkTests(Trust):
    def test_33_apk_signer_certificate_is_read(self):
        apk = fake_apk(b"owner-cert")
        self.assertEqual(us.apk_signer_certs(apk), [hashlib.sha256(b"owner-cert").hexdigest()])
        self.refused(us.apk_signer_certs, b"PK\x05\x06" + b"\0" * 18)

    def test_34_receiver_apk_needs_signed_manifest_and_pinned_certificate(self):
        from core import adb_control as A
        good, evil = fake_apk(b"owner-cert"), fake_apk(b"evil-cert")
        sec = {"android_cert_sha256": hashlib.sha256(b"owner-cert").hexdigest()}

        def m(apk, security=sec):
            return self.manifest(apk, channel="alici", platform="android", name="friday-alici.apk",
                                 security=security)

        def fetch(manifest):
            return lambda url, limit: self.keyring_bytes if url == A.ALICI_KEYRING else manifest
        with patch.object(A, "_download", side_effect=fetch(m(good))):
            self.assertTrue(A._verify_alici(good)[0])
            self.assertTrue(A._verify_alici(good, installed_code=10)[0])     # the same version again
            self.refused(A._verify_alici, good, installed_code=11)            # never older (audit M-4)
        for apk, manifest in ((evil, m(evil)), (good + b"x", m(good)), (good, m(good, security={}))):
            with self.subTest(), patch.object(A, "_download", side_effect=fetch(manifest)):
                self.refused(A._verify_alici, apk)


class UpdaterIntegration(Trust):
    """The real app_updater on a real Git fixture: ZIP and Git installs."""

    def fixture(self):
        f = test_release_package.ReleasePackage()
        f.setUp()
        self.addCleanup(f.doCleanups)
        (f.root / "gui").mkdir()
        (f.root / "gui/window.py").write_bytes(b"# new GUI")
        f.commit()
        f.sha = f.git("rev-parse", "HEAD").strip()
        f.build()
        return f

    def zip_install(self, f):
        install = f.base / "installed"
        install.mkdir()
        (install / "main.py").write_bytes(b"# previous FRIDAY")
        (install / "requirements.txt").write_bytes((f.root / "requirements.txt").read_bytes())
        (install / "update_channel.json").write_text('{"branch":"main"}')
        return install

    def responses(self, f, payload, manifest):
        return [json.dumps({"sha": f.sha}).encode(), self.keyring_bytes, manifest, payload]

    def test_35_zip_install_verified_then_downgrade_refused(self):
        from core import app_updater
        f = self.fixture()
        payload = f.archive.read_bytes()
        install = self.zip_install(f)
        with patch.object(app_updater, "_get", side_effect=self.responses(
                f, payload, self.manifest(payload, commit=f.sha, version=10))):
            self.assertTrue(app_updater.update(install, progress=lambda _: None)[0])
        self.assertEqual((install / "gui/window.py").read_bytes(), b"# new GUI")
        self.assertEqual(us.state()["installed_version"], 10)
        self.assertTrue(app_updater.security_status()["enforced"])
        log = (self.dir / "update_security.jsonl").read_text()
        self.assertIn('"verified"', log)
        self.assertIn('"installed"', log)

    def test_36_zip_tampered_payload_changes_nothing(self):
        from core import app_updater
        f = self.fixture()
        payload = f.archive.read_bytes()
        install = self.zip_install(f)
        for bad, manifest in ((payload + b"x", self.manifest(payload, commit=f.sha)),
                              (payload, self.manifest(payload, commit="0" * 40)),
                              (payload, self.manifest(payload, commit=f.sha, signer=Ed25519PrivateKey.generate()))):
            with self.subTest(), patch.object(app_updater, "_get", side_effect=self.responses(f, bad, manifest)):
                with self.assertRaisesRegex(RuntimeError, "güvenlik doğrulaması"):
                    app_updater.update(install, progress=lambda _: None)
            self.assertEqual((install / "main.py").read_bytes(), b"# previous FRIDAY")
            self.assertFalse((install / "gui").exists())
            self.assertFalse((install / ".aether-update.lock").exists())

    def test_37_zip_slip_and_symlink_entries_refused(self):
        from tools.release_package import verified_files
        f = self.fixture()
        for name, attr in (("../evil.py", 0), ("gui/../../evil.py", 0), ("C:/evil.py", 0),
                           ("link", (0o120777 << 16))):
            buf = io.BytesIO()
            with zipfile.ZipFile(f.archive) as src, zipfile.ZipFile(buf, "w") as dst:
                for item in src.infolist():
                    dst.writestr(item, src.read(item))
                info = zipfile.ZipInfo(name)
                info.external_attr = attr
                dst.writestr(info, b"x")
            with self.subTest(name=name), self.assertRaises(ValueError):
                verified_files(buf.getvalue(), f.sha)

    def test_38_git_install_requires_tree_equal_to_signed_bytes(self):
        from core import app_updater
        f = self.fixture()
        new = f.sha
        payload = f.archive.read_bytes()
        old = f.git("rev-parse", "HEAD~1").strip()
        # a signed archive of a DIFFERENT tree, claimed for the new commit
        evil = test_release_package.ReleasePackage()
        evil.setUp()
        self.addCleanup(evil.doCleanups)
        (evil.root / "gui").mkdir()
        (evil.root / "gui/window.py").write_bytes(b"# evil GUI")
        evil.commit()
        evil.build()
        evil_sha = evil.git("rev-parse", "HEAD").strip().encode()
        evil.rewrite(lambda name, data: data.replace(evil_sha, new.encode()) if name == release.MANIFEST else data)
        evil_payload = evil.archive.read_bytes()
        f.git("reset", "-q", "--hard", old)
        branch = f.git("symbolic-ref", "--short", "HEAD").strip()
        git = app_updater._git

        def local_git(root, *args):
            if args[0] == "fetch":
                return git(root, "fetch", str(root), new)
            return git(root, *args)
        with patch.object(app_updater, "_git", side_effect=local_git):
            with patch.object(app_updater, "_get", side_effect=[
                    self.keyring_bytes, self.manifest(evil_payload, commit=new, channel=branch), evil_payload]):
                with self.assertRaisesRegex(RuntimeError, "Git içeriği imzalı paketle aynı değil"):
                    app_updater.update(f.root, progress=lambda _: None)
            self.assertEqual(f.git("rev-parse", "HEAD").strip(), old)
            with patch.object(app_updater, "_get", side_effect=[
                    self.keyring_bytes, self.manifest(payload, commit=new, channel=branch), payload]):
                self.assertTrue(app_updater.update(f.root, progress=lambda _: None)[0])
            self.assertEqual(f.git("rev-parse", "HEAD").strip(), new)

    def test_38b_freeze_is_reported(self):
        """Security audit M-9: an out-of-date signed manifest for the newest release is a warning."""
        from core import app_updater
        sha = "c" * 40
        fresh = self.manifest(commit=sha)
        old = self.manifest(commit=sha, now=NOW - 40 * 86400)
        with patch.object(app_updater, "_get", side_effect=[self.keyring_bytes, fresh]):
            self.assertEqual(app_updater._freshness(sha), "")
        with patch.object(app_updater, "_get", side_effect=[self.keyring_bytes, old]):
            self.assertIn("dondurma", app_updater._freshness(sha))
        with patch.object(app_updater, "_get", side_effect=[self.keyring_bytes, self.manifest(commit="d" * 40)]):
            self.assertIn("başka bir commit", app_updater._freshness(sha))

    def test_38b_the_laptop_takes_the_receiver_as_the_workflow_signs_it(self):
        """The very command of android-receiver.yml, and the check before the APK goes onto the projector."""
        import re
        import shlex
        from cryptography.hazmat.primitives import serialization as ser
        from core import adb_control as ac
        wf = (Path(__file__).resolve().parents[1] / ".github/workflows/android-receiver.yml").read_text("utf-8")
        words = shlex.split(re.search(r"publisher_keys\.py (sign-release .*?--out \S+)", wf, re.S)[1].replace("\\\n", " "))
        out, apk, cert = Path(self.tmp.name), b"PK made up receiver", hashlib.sha256(b"owner-cert").hexdigest()
        (out / "a.apk").write_bytes(apk)
        real = {"out/friday-alici.apk": str(out / "a.apk"), "$(cat out/alici-version.txt)": "50", "$GITHUB_SHA": "c" * 40, "$cert": cert,
                "out/friday-alici.signed.json": str(out / "m.json")}
        pem = self.release.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption()).decode()
        with patch.dict(os.environ, {"FRIDAY_RELEASE_KEY": pem}):
            pk.main([real.get(w, w) for w in words])

        def verify(blob, signer=cert, installed=45):
            with patch.object(ac, "_download", lambda url, _limit: self.keyring_bytes if url == ac.ALICI_KEYRING else (out / "m.json").read_bytes()), \
                    patch.object(us, "apk_signer_certs", return_value=[signer]):
                return ac._verify_alici(blob, installed)
        self.assertTrue(verify(apk)[0])
        self.refused(verify, apk + b"!")
        self.refused(verify, apk, "0" * 64)
        self.refused(verify, apk, cert, 51)                                        # never an older one

    def test_39_unenrolled_update_is_labelled_unverified(self):
        from core import app_updater
        (self.dir / "roots.json").unlink()
        self.assertFalse(us.enrolled())
        self.assertIn("DOĞRULANMAMIŞ", app_updater.security_status()["label"])
        f = self.fixture()
        install = self.zip_install(f)
        seen = []
        with patch.object(app_updater, "_get", side_effect=[
                json.dumps({"sha": f.sha}).encode(), OSError("offline")]), \
                patch("core.update_trust.trusted_key", return_value=None):
            with self.assertRaises(Exception):
                app_updater.update(install, progress=seen.append)
        self.assertTrue(any("DOĞRULANMAMIŞ" in s for s in seen))


class WorkflowHardening(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[1]

    def test_40_every_action_is_pinned_by_commit_sha(self):
        import re
        bad = []
        for wf in sorted((self.ROOT / ".github/workflows").glob("*.yml")):
            for line in wf.read_text("utf-8").splitlines():
                m = re.search(r"uses:\s*([^\s#]+)", line)
                if m and not m.group(1).startswith("./") and not re.search(r"@[0-9a-f]{40}$", m.group(1)):
                    bad.append(f"{wf.name}: {m.group(1)}")
        self.assertEqual(bad, [])

    def test_41_every_workflow_declares_least_privilege(self):
        missing = [wf.name for wf in (self.ROOT / ".github/workflows").glob("*.yml")
                   if "\npermissions:" not in "\n" + wf.read_text("utf-8")]
        self.assertEqual(missing, [])

    def test_41b_every_workflow_parses(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML yok")
        for wf in sorted((self.ROOT / ".github/workflows").glob("*.yml")):
            with self.subTest(wf.name):
                self.assertIsInstance(yaml.safe_load(wf.read_text("utf-8")), dict)

    def test_42_signing_never_runs_for_pull_requests(self):
        text = (self.ROOT / ".github/workflows/release-sign.yml").read_text("utf-8")
        self.assertNotIn("pull_request", text)
        self.assertIn("environment: friday-release", text)
        self.assertIn("FRIDAY_RELEASE_KEY", text)


if __name__ == "__main__":
    unittest.main()
