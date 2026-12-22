"""FRIDAY's update trust: one policy for every channel that installs FRIDAY code.

Trust model (two keys, TUF-style, smallest that resists a stolen GitHub account):

  ROOT key     — offline, kept by the owner (never on GitHub). Its public half is pinned on each
                 computer BEFORE any update is trusted (`tools/publisher_keys.py enroll-root`, or
                 `init` on the owner's own PC). It signs only the KEYRING.
  RELEASE key  — online (a GitHub Actions *environment* secret). It signs only RELEASE MANIFESTS.
  KEYRING      — signed by a root key: which release keys are valid, from when to when, which are
                 revoked, the minimum secure version, and (for root rotation) the next roots.
                 Its version only ever grows on a computer, so a revocation can never be undone by
                 replaying an older keyring.
  MANIFEST     — signed by a release key: product, channel, version, platform, architecture,
                 commit, artifact name/size/SHA-256, timestamp, expiry. A recovery manifest (the
                 only way to go back to an older version) must be signed by a ROOT key.

Nothing that arrives with an update can make itself trusted: keys come only from the pinned roots
through a root-signed keyring. GitHub's API, HTTPS and download URLs are transport, not trust.

Wire format: an envelope {"signed": <document>, "signatures": [{"key_id", "sig"}]}; the signature
is Ed25519 over  b"FRIDAY-SIGNED/1\\n" + <type> + b"\\n" + canonical(<document>).
canonical() = UTF-8 JSON, keys sorted, no whitespace, ASCII escapes; documents may hold only
objects, arrays, strings, booleans, null and integers (no floats). Parsing rejects duplicate keys,
so two spellings of the same JSON cannot carry different meanings past the check.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import base64
import binascii
import hashlib
import json
import os
import re
import time
from pathlib import Path

DOMAIN = b"FRIDAY-SIGNED/1\n"
PRODUCT = "FRIDAY"
MAX_DOC = 256 * 1024
MAX_INT = 2 ** 53
KEYRING, MANIFEST = "friday-keyring", "friday-release"
CLOCK_SKEW = 10 * 60


class UpdateSecurityError(ValueError):
    """The update is not trusted. The message says why, in Turkish, for the user."""


def _only_security_errors(fn):
    """Hostile input must end in ONE kind of refusal, logged and shown the same way: a malformed
    document that made a parser raise TypeError, struct.error or RecursionError used to escape
    the callers' handlers (security audit M-3)."""
    import functools
    import struct

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except UpdateSecurityError:
            raise
        except (TypeError, KeyError, IndexError, AttributeError, ValueError, OverflowError,
                RecursionError, struct.error, UnicodeError) as exc:
            raise UpdateSecurityError(f"belge bozuk ya da beklenmedik biçimde ({type(exc).__name__})") from None
    return wrapper


# ── canonical JSON ─────────────────────────────────────────────────────────────────────────
def _check_types(value, depth=0):
    if depth > 16:
        raise UpdateSecurityError("çok iç içe belge")
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return
    if isinstance(value, int):
        if abs(value) > MAX_INT:
            raise UpdateSecurityError("sayı sınır dışı")
        return
    if isinstance(value, list):
        for v in value:
            _check_types(v, depth + 1)
        return
    if isinstance(value, dict):
        for k, v in value.items():
            if not isinstance(k, str):
                raise UpdateSecurityError("anahtar metin olmalı")
            _check_types(v, depth + 1)
        return
    raise UpdateSecurityError(f"izin verilmeyen değer türü: {type(value).__name__}")


def canonical(doc) -> bytes:
    _check_types(doc)
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def _no_duplicates(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise UpdateSecurityError("yinelenen JSON alanı")
        out[k] = v
    return out


def _no_float(_text):
    raise UpdateSecurityError("ondalık sayı kabul edilmez")


@_only_security_errors
def loads_strict(data: bytes):
    if not isinstance(data, (bytes, bytearray)) or len(data) > MAX_DOC:
        raise UpdateSecurityError("belge boyutu geçersiz")
    try:
        return json.loads(bytes(data).decode("utf-8"), object_pairs_hook=_no_duplicates,
                          parse_float=_no_float, parse_constant=_no_float)
    except UpdateSecurityError:
        raise
    except (UnicodeDecodeError, ValueError):
        raise UpdateSecurityError("bozuk JSON") from None


# ── keys and signatures ────────────────────────────────────────────────────────────────────
def key_id(raw_public: bytes) -> str:
    return hashlib.sha256(b"friday-key\n" + bytes(raw_public)).hexdigest()[:24]


def _raw(b64: str) -> bytes:
    try:
        raw = base64.b64decode(b64, validate=True)
    except (binascii.Error, TypeError, ValueError):
        raise UpdateSecurityError("bozuk anahtar kodlaması") from None
    if len(raw) != 32:
        raise UpdateSecurityError("Ed25519 açık anahtarı 32 bayt olmalı")
    return raw


def public_raw(private_key) -> bytes:
    from cryptography.hazmat.primitives import serialization
    return private_key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def message(doc_type: str, doc) -> bytes:
    return DOMAIN + doc_type.encode("ascii") + b"\n" + canonical(doc)


def sign(doc_type: str, doc, private_keys) -> bytes:
    """An envelope signed by each key (used by tools/publisher_keys.py and CI, never by FRIDAY)."""
    msg = message(doc_type, doc)
    sigs = [{"key_id": key_id(public_raw(k)), "sig": base64.b64encode(k.sign(msg)).decode("ascii")}
            for k in private_keys]
    return canonical({"signed": doc, "signatures": sigs}) + b"\n"


@_only_security_errors
def verify_envelope(doc_type: str, data: bytes, trusted: dict) -> tuple[dict, list]:
    """(document, ids of the trusted keys that signed it). `trusted` = {key_id: raw public key}.
    At least one valid signature by a trusted key is required; others are ignored."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    env = loads_strict(data)
    if not isinstance(env, dict) or set(env) != {"signed", "signatures"}:
        raise UpdateSecurityError("imza zarfı biçimi geçersiz")
    doc, sigs = env["signed"], env["signatures"]
    if not isinstance(doc, dict) or doc.get("type") != doc_type:
        raise UpdateSecurityError(f"beklenen belge türü değil ({doc_type})")
    if not isinstance(sigs, list) or not sigs or len(sigs) > 8:
        raise UpdateSecurityError("imza yok")
    msg = message(doc_type, doc)
    signers = []
    for s in sigs:
        if not isinstance(s, dict) or set(s) != {"key_id", "sig"}:
            raise UpdateSecurityError("imza biçimi geçersiz")
        raw = trusted.get(s["key_id"])
        if raw is None:
            continue                                     # an unknown key proves nothing
        try:
            sig = base64.b64decode(s["sig"], validate=True)
            Ed25519PublicKey.from_public_bytes(raw).verify(sig, msg)
        except (InvalidSignature, binascii.Error, ValueError, TypeError):
            raise UpdateSecurityError("imza doğrulanamadı (değiştirilmiş belge ya da sahte imza)") from None
        signers.append(s["key_id"])
    if not signers:
        raise UpdateSecurityError("güvenilen bir anahtarın imzası yok (bilinmeyen ya da iptal edilmiş yayıncı)")
    return doc, signers


# ── this computer's trust store ────────────────────────────────────────────────────────────
def trust_dir() -> Path:
    from core.update_trust import pin_path
    return pin_path().parent


def _atomic_json(path: Path, data: dict) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(canonical(data))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _read_json(path: Path) -> dict:
    if path.is_symlink():
        raise UpdateSecurityError("güven dosyası bağlantı olamaz")
    try:
        data = loads_strict(path.read_bytes())
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise UpdateSecurityError("güven dosyası bozuk")
    return data


@_only_security_errors
def roots() -> dict:
    """{key_id: raw} — the root keys pinned on this computer (empty: not enrolled yet).
    The older single-key pin (core/update_trust.py, v1 signatures) is a separate, legacy policy."""
    out = {}
    data = _read_json(trust_dir() / "roots.json")
    items = data.get("roots", [])
    if not isinstance(items, list):
        raise UpdateSecurityError("güven kökü dosyası bozuk")
    for item in items:
        if not isinstance(item, dict):
            raise UpdateSecurityError("güven kökü dosyası bozuk")
        raw = _raw(item.get("public_key", ""))
        if key_id(raw) != item.get("key_id"):
            raise UpdateSecurityError("güven kökü dosyası tutarsız")
        out[item["key_id"]] = raw
    if data and not out:
        raise UpdateSecurityError("güven kökü dosyası boş")
    return out


def enrolled() -> bool:
    try:
        return bool(roots())
    except UpdateSecurityError:
        return True             # a damaged store is NOT "no store": stay strict, refuse updates


def fingerprint(raw: bytes) -> str:
    return hashlib.sha256(bytes(raw)).hexdigest()


def enroll_root(public_b64: str, expected_fingerprint: str, installed_version: int = 0) -> str:
    """Pin a root key. The fingerprint must come from an independent channel (the owner).
    installed_version = what this computer runs now: from then on only NEWER signed releases
    install (audit M-1: starting at 0 let the first signed update be any old release)."""
    raw = _raw(public_b64)
    if fingerprint(raw) != str(expected_fingerprint).strip().lower():
        raise UpdateSecurityError("parmak izi eşleşmedi; anahtar kaydedilmedi")
    if type(installed_version) is not int or installed_version < 0:
        raise UpdateSecurityError("kurulu sürüm geçersiz")
    path = trust_dir() / "roots.json"
    data = _read_json(path)
    items = [i for i in data.get("roots", []) if i.get("key_id") != key_id(raw)]
    items.append({"key_id": key_id(raw), "public_key": public_b64})
    first = not (trust_dir() / "state.json").exists()
    if first:
        save_state(installed_version=installed_version)
    else:
        current = state()
        save_state(installed_version=max(current["installed_version"], installed_version))
    _atomic_json(path, {"roots": items})
    return key_id(raw)


def local_version(root) -> int:
    """This installation's release number: the commit count on its branch (what CI signs as
    `version`). 0 when it cannot be read (a ZIP install without a recorded version)."""
    import subprocess
    from pathlib import Path as _P
    root = _P(root)
    if (root / ".git").exists():
        try:
            out = subprocess.run(["git", "-C", str(root), "rev-list", "--count", "HEAD"], capture_output=True,
                                 text=True, encoding="utf-8", errors="replace", timeout=30, stdin=subprocess.DEVNULL)
            return int(out.stdout.strip()) if out.returncode == 0 else 0
        except (OSError, ValueError, subprocess.SubprocessError):
            return 0
    try:
        v = json.loads((root / ".aether-update.json").read_text("utf-8")).get("version", 0)
        return v if type(v) is int and v > 0 else 0
    except (OSError, ValueError, AttributeError):
        return 0


@_only_security_errors
def state() -> dict:
    path = trust_dir() / "state.json"
    if not path.exists() and (trust_dir() / "roots.json").exists():
        # Deleting the state file must not quietly erase rollback protection (audit L-4).
        raise UpdateSecurityError("güncelleme durum dosyası eksik; tools/publisher_keys.py repair-state ile onarın")
    s = _read_json(path)
    out = {}
    for key in ("keyring_version", "installed_version", "last_timestamp"):
        v = s.get(key, 0)
        if type(v) is not int or v < 0:
            raise UpdateSecurityError("güncelleme durum dosyası bozuk")
        out[key] = v
    out["channel"] = str(s.get("channel", ""))
    return out


def save_state(**changes) -> dict:
    path = trust_dir() / "state.json"
    s = state() if path.exists() else {"keyring_version": 0, "installed_version": 0, "last_timestamp": 0, "channel": ""}
    s.update(changes)
    _atomic_json(path, s)
    return s


def log_event(event: str, **detail) -> None:
    try:
        line = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": event,
                **{k: str(v)[:200] for k, v in detail.items()}}
        trust_dir().mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(trust_dir() / "update_security.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
    except OSError as _swallowed_exc:
        _swallowed(_swallowed_exc)


# ── keyring ────────────────────────────────────────────────────────────────────────────────
def _int(doc, key, low=0):
    v = doc.get(key)
    if type(v) is not int or v < low:
        raise UpdateSecurityError(f"'{key}' geçersiz")
    return v


@_only_security_errors
def verify_keyring(data: bytes, now: int | None = None, *, pinned: dict | None = None,
                   floor: int | None = None) -> dict:
    """The keyring, checked against the pinned roots; never older than one already seen here."""
    now = int(now if now is not None else time.time())
    pinned = roots() if pinned is None else pinned
    if not pinned:
        raise UpdateSecurityError("güven kökü kurulmamış")
    doc, signers = verify_envelope(KEYRING, data, pinned)
    if doc.get("product") != PRODUCT:
        raise UpdateSecurityError("başka bir ürünün anahtar listesi")
    version = _int(doc, "version", 1)
    floor = state()["keyring_version"] if floor is None else floor
    if version < floor:
        raise UpdateSecurityError(f"eski anahtar listesi (sürüm {version} < {floor}); tekrar oynatma reddedildi")
    if _int(doc, "expires") <= now:
        raise UpdateSecurityError("anahtar listesinin süresi dolmuş")
    _int(doc, "min_secure_version")
    keys = doc.get("keys")
    revoked = doc.get("revoked", [])
    if not isinstance(keys, list) or not isinstance(revoked, list):
        raise UpdateSecurityError("anahtar listesi biçimi geçersiz")
    for k in keys:
        if not isinstance(k, dict) or key_id(_raw(k.get("public_key", ""))) != k.get("key_id"):
            raise UpdateSecurityError("anahtar kimliği tutarsız")
    nxt = doc.get("next_roots")
    if nxt is not None:
        # Root rotation (audit M-2): the new root proves it is held by signing this same keyring.
        # The publisher keeps signing every keyring with BOTH roots and listing next_roots until
        # all computers have moved, so one that was offline for a while still follows.
        if not isinstance(nxt, list) or not nxt:
            raise UpdateSecurityError("yeni kök listesi geçersiz")
        new = {}
        for item in nxt:
            raw = _raw(item.get("public_key", ""))
            if key_id(raw) != item.get("key_id"):
                raise UpdateSecurityError("yeni kök kimliği tutarsız")
            new[key_id(raw)] = raw
        _, new_signers = verify_envelope(KEYRING, data, new)
        doc = dict(doc, _next_roots=new)
    return dict(doc, _signers=signers)


@_only_security_errors
def release_keys(keyring: dict, now: int, *, at: int | None = None) -> dict:
    """{key_id: raw} of release keys valid now (and at the manifest's time), never revoked ones."""
    revoked = set(keyring.get("revoked", []))
    out = {}
    for k in keyring["keys"]:
        roles = k.get("roles", [])
        if not isinstance(roles, list) or "release" not in roles or k["key_id"] in revoked:
            continue
        nb, na = int(k.get("not_before", 0)), int(k.get("not_after", MAX_INT))
        if not (nb - CLOCK_SKEW <= now <= na):
            continue
        if at is not None and not (nb - CLOCK_SKEW <= at <= na):
            continue
        out[k["key_id"]] = _raw(k["public_key"])
    return out


def accept_keyring(keyring: dict) -> None:
    """Remember the newest keyring version (so revocations stick) and rotate roots if it says so."""
    changes = {"keyring_version": max(state()["keyring_version"], keyring["version"])}
    nxt = keyring.get("_next_roots")
    if nxt:
        items = [{"key_id": kid, "public_key": base64.b64encode(raw).decode("ascii")} for kid, raw in sorted(nxt.items())]
        _atomic_json(trust_dir() / "roots.json", {"roots": items})
        log_event("root_rotated", keyring_version=keyring["version"], roots=",".join(i["key_id"] for i in items))
    save_state(**changes)


# ── release manifest ───────────────────────────────────────────────────────────────────────
MANIFEST_FIELDS = {"type", "format", "product", "channel", "version", "release_id", "source_commit", "platform",
                   "architecture", "min_supported_version", "security_version", "artifact", "dependencies_sha256",
                   "key_id", "timestamp", "expires", "recovery", "security"}


@_only_security_errors
def verify_manifest(data: bytes, keyring: dict, *, expect: dict, installed_version: int,
                    now: int | None = None, last_timestamp: int = 0) -> dict:
    """The release manifest, checked: signer, identity, platform, version policy, freshness."""
    now = int(now if now is not None else time.time())
    pinned_roots = roots() if expect.get("_roots") is None else expect["_roots"]
    # a recovery manifest is the only downgrade path, and only a ROOT key may sign one
    try:
        peek = loads_strict(data)["signed"]
    except (UpdateSecurityError, KeyError, TypeError):
        raise UpdateSecurityError("sürüm belgesi bozuk") from None
    recovery = isinstance(peek, dict) and peek.get("recovery") is True
    at = peek.get("timestamp") if isinstance(peek, dict) else None
    trusted = pinned_roots if recovery else release_keys(keyring, now, at=at if type(at) is int else None)
    doc, signers = verify_envelope(MANIFEST, data, trusted)
    if set(doc) - MANIFEST_FIELDS or not {"format", "product", "channel", "version", "platform", "architecture",
                                         "artifact", "timestamp", "source_commit"} <= set(doc):
        raise UpdateSecurityError("sürüm belgesinde eksik ya da bilinmeyen alan")
    if doc["format"] != 2:
        raise UpdateSecurityError("bilinmeyen sürüm belgesi biçimi")
    for field in ("product", "channel", "platform", "architecture"):
        want = expect.get(field, PRODUCT if field == "product" else None)
        if want is not None and doc.get(field) != want:
            raise UpdateSecurityError(f"yanlış {field}: {doc.get(field)!r} (beklenen {want!r})")
    if "source_commit" in expect and doc["source_commit"] != expect["source_commit"]:
        raise UpdateSecurityError("imzalı sürüm başka bir commit için")
    version = _int(doc, "version", 1)
    ts = _int(doc, "timestamp", 1)
    if ts > now + CLOCK_SKEW:
        raise UpdateSecurityError("sürüm belgesi gelecekten")
    if "expires" in doc and _int(doc, "expires") <= now:
        raise UpdateSecurityError("sürüm belgesinin süresi dolmuş")
    floor = max(int(keyring.get("min_secure_version", 0)), int(doc.get("min_supported_version", 0) or 0))
    if version < int(keyring.get("min_secure_version", 0)):
        raise UpdateSecurityError("güvenli olmayan (iptal edilmiş) bir sürüm")
    if recovery:
        if version < floor:
            raise UpdateSecurityError("kurtarma bile en düşük güvenli sürümün altına inemez")
    else:
        if version <= installed_version:
            raise UpdateSecurityError(f"eski ya da aynı sürüm ({version} ≤ {installed_version}); "
                                      "eski sürüme düşürme reddedildi")
        if ts < last_timestamp:
            raise UpdateSecurityError("daha eski tarihli bir sürüm belgesi; tekrar oynatma reddedildi")
    art = doc["artifact"]
    if (not isinstance(art, dict) or set(art) != {"name", "size", "sha256"} or not isinstance(art["name"], str)
            or type(art["size"]) is not int or not re.fullmatch(r"[0-9a-f]{64}", str(art["sha256"]))):
        raise UpdateSecurityError("dosya bilgisi geçersiz")
    if expect.get("artifact_name") and art["name"] != expect["artifact_name"]:
        raise UpdateSecurityError("beklenen dosya değil")
    if art["size"] <= 0 or art["size"] > expect.get("max_size", 150 * 1024 * 1024):
        raise UpdateSecurityError("dosya boyutu sınır dışı")
    if "security" in doc and not isinstance(doc["security"], dict):
        raise UpdateSecurityError("güvenlik bilgisi geçersiz")
    return dict(doc, _signers=signers)


@_only_security_errors
def check_artifact(doc: dict, payload: bytes) -> None:
    art = doc["artifact"]
    if len(payload) != art["size"]:
        raise UpdateSecurityError("dosya eksik ya da fazla indirilmiş (boyut tutmuyor)")
    if hashlib.sha256(payload).hexdigest() != art["sha256"]:
        raise UpdateSecurityError("dosya değiştirilmiş (SHA-256 tutmuyor)")


def installed(doc: dict) -> None:
    """After a verified install: never accept this version, or anything older, again."""
    s = state()
    save_state(installed_version=max(s["installed_version"], int(doc["version"])),
               last_timestamp=max(s["last_timestamp"], int(doc["timestamp"])), channel=doc.get("channel", ""))
    log_event("installed", version=doc["version"], commit=doc.get("source_commit", ""),
              key=",".join(doc.get("_signers", [])))


@_only_security_errors
def apk_signer_certs(payload: bytes) -> list[str]:
    """SHA-256 of each signer certificate in an APK's v2/v3 signing block (read, not verified:
    Android itself verifies the signature on install; we only check WHO it claims to be)."""
    import struct
    eocd = payload.rfind(b"PK\x05\x06", max(0, len(payload) - 65557))
    if eocd < 0:
        raise UpdateSecurityError("APK biçimi bozuk")
    cd_offset = struct.unpack_from("<I", payload, eocd + 16)[0]
    if cd_offset < 32 or payload[cd_offset - 16:cd_offset] != b"APK Sig Block 42":
        raise UpdateSecurityError("APK imza bloğu yok (v2 imzası gerekli)")
    size = struct.unpack_from("<Q", payload, cd_offset - 24)[0]
    start = cd_offset - size - 8
    if start < 0 or struct.unpack_from("<Q", payload, start)[0] != size:
        raise UpdateSecurityError("APK imza bloğu tutarsız")
    pos, end, certs = start + 8, cd_offset - 24, []

    def seq(buf, p):
        n = struct.unpack_from("<I", buf, p)[0]
        return buf[p + 4:p + 4 + n], p + 4 + n

    while pos + 12 <= end:
        length = struct.unpack_from("<Q", payload, pos)[0]
        block_id = struct.unpack_from("<I", payload, pos + 8)[0]
        value = payload[pos + 12:pos + 8 + length]
        pos += 8 + length
        if block_id not in (0x7109871A, 0xF05368C0):       # v2, v3
            continue
        signers, _ = seq(value, 0)
        p = 0
        while p < len(signers):
            signer, p = seq(signers, p)
            signed, _ = seq(signer, 0)
            _digests, q = seq(signed, 0)
            cert_list, _ = seq(signed, q)
            c = 0
            while c < len(cert_list):
                cert, c = seq(cert_list, c)
                certs.append(hashlib.sha256(cert).hexdigest())
    if not certs:
        raise UpdateSecurityError("APK imzacı sertifikası bulunamadı")
    return sorted(set(certs))


def status() -> dict:
    """For the window and the audit: is update verification enforced here, and how."""
    try:
        r = roots()
        s = state()
        return {"enforced": bool(r), "roots": sorted(r), "keyring_version": s["keyring_version"],
                "installed_version": s["installed_version"], "problem": ""}
    except UpdateSecurityError as exc:
        return {"enforced": True, "roots": [], "keyring_version": 0, "installed_version": 0, "problem": str(exc)}
