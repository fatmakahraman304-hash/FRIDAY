"""FRIDAY publisher keys — run by the OWNER on their own computer (and the release key in CI).

Private keys never go into the repository, into chat or into documentation. Root keys are
passphrase-encrypted files the owner keeps offline (e.g. a USB stick plus a second copy).

  init           new root key + first release key + keyring v1 (prints the root fingerprint)
  release-key    a new release key (for rotation); prints the public key
  keyring        sign a new keyring version (add/rotate/revoke keys, minimum secure version,
                 next roots for root rotation) with the root key(s)
  sign-release   sign a release manifest for an artifact (CI uses this with the release key)
  sign-recovery  sign a ROOT-signed recovery manifest (the only allowed downgrade)
  enroll-root    pin a root public key on THIS computer (needs its fingerprint from the owner);
                 records the installed version so nothing older installs afterwards
  repair-state   rewrite a lost state file (never lower than the installed version you give)
  fingerprint    show a public key's fingerprint and key id
  verify         check a keyring + manifest + artifact offline, exactly as FRIDAY does

See docs/publisher-key-management.md.
"""
from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import update_security as us  # noqa: E402

DAY = 86400


def _passphrase(prompt: str, confirm: bool = False) -> bytes:
    env = os.environ.get("FRIDAY_KEY_PASSPHRASE")
    if env:
        return env.encode()
    first = getpass.getpass(prompt)
    if confirm and getpass.getpass("Tekrar: ") != first:
        raise SystemExit("Parolalar aynı değil.")
    if len(first) < 12:
        raise SystemExit("Parola en az 12 karakter olmalı.")
    return first.encode()


def new_key():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    return Ed25519PrivateKey.generate()


def save_private(key, path: Path, passphrase: bytes | None) -> None:
    from cryptography.hazmat.primitives import serialization
    enc = (serialization.BestAvailableEncryption(passphrase) if passphrase
           else serialization.NoEncryption())
    data = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, enc)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)   # never overwrite a key
    with os.fdopen(fd, "wb") as f:
        f.write(data)


def load_private(path_or_pem, passphrase: bytes | None = None):
    from cryptography.hazmat.primitives.serialization import load_pem_private_key
    data = path_or_pem if isinstance(path_or_pem, bytes) else Path(path_or_pem).read_bytes()
    try:
        return load_pem_private_key(data, password=None)
    except TypeError:
        return load_pem_private_key(data, password=passphrase or _passphrase("Anahtar parolası: "))


def pub_b64(key) -> str:
    return base64.b64encode(us.public_raw(key)).decode("ascii")


def describe(public_b64: str) -> dict:
    raw = us._raw(public_b64)
    return {"key_id": us.key_id(raw), "fingerprint": us.fingerprint(raw), "public_key": public_b64}


def keyring_doc(version, release_keys, *, revoked=(), min_secure_version=0, next_roots=(),
                expires_days=365, now=None) -> dict:
    now = int(now or time.time())
    doc = {"type": us.KEYRING, "product": us.PRODUCT, "version": int(version), "timestamp": now,
           "expires": now + int(expires_days) * DAY, "min_secure_version": int(min_secure_version),
           "keys": [dict(k, roles=["release"]) for k in release_keys], "revoked": sorted(set(revoked))}
    if next_roots:
        doc["next_roots"] = [{"key_id": describe(p)["key_id"], "public_key": p} for p in next_roots]
    return doc


def release_key_entry(public_b64, not_before=None, valid_days=400) -> dict:
    nb = int(not_before or time.time())
    return {"key_id": describe(public_b64)["key_id"], "public_key": public_b64,
            "not_before": nb, "not_after": nb + int(valid_days) * DAY}


def manifest_doc(artifact: bytes, *, name, version, commit, channel, platform="any", architecture="any",
                 key_id="", expires_days=30, recovery=False, security=None, min_supported=0,
                 dependencies_sha256="", now=None) -> dict:
    now = int(now or time.time())
    doc = {"type": us.MANIFEST, "format": 2, "product": us.PRODUCT, "channel": channel,
           "version": int(version), "release_id": f"friday-{channel}-{version}-{commit[:12]}",
           "source_commit": commit, "platform": platform, "architecture": architecture,
           "min_supported_version": int(min_supported), "security_version": int(version),
           "artifact": {"name": name, "size": len(artifact), "sha256": hashlib.sha256(artifact).hexdigest()},
           "key_id": key_id, "timestamp": now, "expires": now + int(expires_days) * DAY}
    if dependencies_sha256:
        doc["dependencies_sha256"] = dependencies_sha256
    if recovery:
        doc["recovery"] = True
    if security:
        doc["security"] = security
    return doc


# ── commands ───────────────────────────────────────────────────────────────────────────────
def cmd_init(a):
    out = Path(a.out).expanduser().resolve()
    repo = Path(__file__).resolve().parents[1]
    if repo == out or repo in out.parents:
        raise SystemExit("Anahtar klasörü depo içinde olamaz.")
    root, release = new_key(), new_key()
    save_private(root, out / "root-1.key.pem", _passphrase("Kök anahtar parolası: ", confirm=True))
    save_private(release, out / "release-1.key.pem", None)
    entry = release_key_entry(pub_b64(release))
    ring = keyring_doc(1, [entry])
    (out / "friday-keyring.json").write_bytes(us.sign(us.KEYRING, ring, [root]))
    info = describe(pub_b64(root))
    (out / "root-1.pub.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    print("Kök anahtar (ÇEVRİMDIŞI saklayın):", out / "root-1.key.pem")
    print("Kök açık anahtar:", info["public_key"])
    print("Kök parmak izi (her bilgisayara bunu siz söyleyin):", info["fingerprint"])
    print("Sürüm anahtarı (GitHub ortam gizlisine konacak, sonra bu dosyayı silin):", out / "release-1.key.pem")
    print("Anahtar listesi v1:", out / "friday-keyring.json", "→ depoda security/friday-keyring.json")


def cmd_release_key(a):
    key = new_key()
    save_private(key, Path(a.out), None)
    print(json.dumps(describe(pub_b64(key)), indent=2))


def cmd_keyring(a):
    previous = json.loads(Path(a.previous).read_text("utf-8"))["signed"] if a.previous else None
    version = (previous["version"] + 1) if previous else 1
    keys = list(previous["keys"]) if previous else []
    for k in keys:
        k.pop("roles", None)
    for p in a.add_release or []:
        keys.append(release_key_entry(p, valid_days=a.valid_days))
    revoked = set(previous.get("revoked", []) if previous else []) | set(a.revoke or [])
    keys = [k for k in keys if k["key_id"] not in revoked]
    floor = max(a.min_secure_version, previous.get("min_secure_version", 0) if previous else 0)
    ring = keyring_doc(version, keys, revoked=revoked, min_secure_version=floor,
                       next_roots=a.next_root or (), expires_days=a.expires_days)
    roots = [load_private(p) for p in a.root_key]
    Path(a.out).write_bytes(us.sign(us.KEYRING, ring, roots))
    print(f"Anahtar listesi v{version} yazıldı: {a.out}")


def _signing_key(a):
    if a.key_env:
        pem = os.environ.get(a.key_env, "").encode()
        if not pem.strip():
            raise SystemExit(f"{a.key_env} boş: imza anahtarı yok, imzalanmadı.")
        return load_private(pem)
    return load_private(a.key)


def cmd_sign(a, recovery=False):
    artifact = Path(a.artifact).read_bytes()
    key = _signing_key(a)
    security = {"android_cert_sha256": a.android_cert.lower()} if a.android_cert else None
    doc = manifest_doc(artifact, name=a.name or Path(a.artifact).name, version=a.version, commit=a.commit,
                       channel=a.channel, platform=a.platform, architecture=a.architecture,
                       key_id=us.key_id(us.public_raw(key)), expires_days=a.expires_days,
                       recovery=recovery, security=security, min_supported=a.min_supported,
                       dependencies_sha256=a.dependencies_sha256 or "")
    Path(a.out).write_bytes(us.sign(us.MANIFEST, doc, [key]))
    print(f"İmzalandı: {a.out} (sürüm {a.version}, anahtar {doc['key_id']})")


def cmd_enroll(a):
    version = a.installed_version if a.installed_version is not None else us.local_version(Path(__file__).resolve().parents[1])
    if not version:
        raise SystemExit("Bu kurulumun sürüm numarası okunamadı (ZIP kurulumu). FRIDAY'in yayın başlığındaki "
                         "sayıyı --installed-version ile verin; daha eski sürümler bundan sonra kurulmaz.")
    kid = us.enroll_root(a.public, a.fingerprint, installed_version=version)
    print(f"Güven kökü bu bilgisayara kaydedildi: {kid}. Kurulu sürüm {version}; bundan sonra yalnız daha yeni, "
          "imzalı güncellemeler kurulur.")


def cmd_repair_state(a):
    """The state file was lost: write it again, never lower than what the owner says is installed."""
    path = us.trust_dir() / "state.json"
    if path.exists():
        raise SystemExit("Durum dosyası zaten var; onarım gerekmiyor.")
    if not a.installed_version or a.installed_version < 1:
        raise SystemExit("--installed-version gerekli (kurulu FRIDAY sürüm numarası).")
    us.save_state(installed_version=a.installed_version, keyring_version=a.keyring_version or 0)
    print("Durum dosyası yeniden yazıldı.")


def cmd_fingerprint(a):
    print(json.dumps(describe(a.public), indent=2))


def cmd_verify(a):
    pinned = {}
    for p in a.root:
        raw = us._raw(p)
        pinned[us.key_id(raw)] = raw
    ring = us.verify_keyring(Path(a.keyring).read_bytes(), pinned=pinned, floor=0)
    doc = us.verify_manifest(Path(a.manifest).read_bytes(), ring, expect={"_roots": pinned},
                             installed_version=a.installed_version)
    if a.artifact:
        us.check_artifact(doc, Path(a.artifact).read_bytes())
    print(f"DOĞRULANDI: sürüm {doc['version']} · kanal {doc['channel']} · imzacı {','.join(doc['_signers'])}")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("init"); s.add_argument("--out", required=True); s.set_defaults(f=cmd_init)
    s = sub.add_parser("release-key"); s.add_argument("--out", required=True); s.set_defaults(f=cmd_release_key)
    s = sub.add_parser("keyring")
    s.add_argument("--root-key", action="append", required=True)
    s.add_argument("--previous"); s.add_argument("--out", required=True)
    s.add_argument("--add-release", action="append"); s.add_argument("--revoke", action="append")
    s.add_argument("--next-root", action="append"); s.add_argument("--min-secure-version", type=int, default=0)
    s.add_argument("--expires-days", type=int, default=365); s.add_argument("--valid-days", type=int, default=400)
    s.set_defaults(f=cmd_keyring)
    for name, rec in (("sign-release", False), ("sign-recovery", True)):
        s = sub.add_parser(name)
        s.add_argument("--key"); s.add_argument("--key-env")
        s.add_argument("--artifact", required=True); s.add_argument("--name")
        s.add_argument("--version", type=int, required=True); s.add_argument("--commit", required=True)
        s.add_argument("--channel", default="main"); s.add_argument("--platform", default="any")
        s.add_argument("--architecture", default="any"); s.add_argument("--expires-days", type=int, default=30)
        s.add_argument("--android-cert"); s.add_argument("--min-supported", type=int, default=0)
        s.add_argument("--dependencies-sha256"); s.add_argument("--out", required=True)
        s.set_defaults(f=lambda a, r=rec: cmd_sign(a, recovery=r))
    s = sub.add_parser("enroll-root"); s.add_argument("--public", required=True)
    s.add_argument("--fingerprint", required=True); s.add_argument("--installed-version", type=int)
    s.set_defaults(f=cmd_enroll)
    s = sub.add_parser("repair-state"); s.add_argument("--installed-version", type=int)
    s.add_argument("--keyring-version", type=int); s.set_defaults(f=cmd_repair_state)
    s = sub.add_parser("fingerprint"); s.add_argument("--public", required=True); s.set_defaults(f=cmd_fingerprint)
    s = sub.add_parser("verify"); s.add_argument("--root", action="append", required=True)
    s.add_argument("--keyring", required=True); s.add_argument("--manifest", required=True)
    s.add_argument("--artifact"); s.add_argument("--installed-version", type=int, default=0)
    s.set_defaults(f=cmd_verify)
    a = p.parse_args(argv)
    try:
        a.f(a)
    except us.UpdateSecurityError as exc:
        raise SystemExit(f"REDDEDİLDİ: {exc}")


if __name__ == "__main__":
    main()
