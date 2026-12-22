"""Encryption of the shared memory (gist) on the device, before it leaves it.

A "secret" gist is only unlisted: whoever has its address can read it. So every file FRIDAY puts there is
sealed with AES-256-GCM. The key is made on the owner's device, kept in protected settings, and carried to
other devices only inside the setup link / QR code (the part after '#', which browsers never send). It is
never written to GitHub.

One sealed file is one line of text (same format in web/vault.js and the receiver's Vault.java):

    FRIDAY1.<kid>.<nonce>.<ciphertext+tag>        base64url without padding

`kid` names the key (8 hex digits of a hash; says "wrong key" without revealing it). The nonce is random for
every write. The version, kid and FILE NAME are authenticated: a sealed file copied over another name, or
changed by one bit, does not open.
"""
from __future__ import annotations

import base64
import hashlib
import os
import secrets

PREFIX = "FRIDAY1."
PLAIN_OK = {"README.md", "moved.json"}        # the only files that are readable by design


class VaultError(ValueError):
    """A sentence for the owner, in Turkish."""


def new_key() -> str:
    return secrets.token_hex(32)


def valid_key(key) -> bool:
    try:
        return isinstance(key, str) and len(key) == 64 and len(bytes.fromhex(key)) == 32
    except ValueError:
        return False


def kid(key: str) -> str:
    return hashlib.sha256(b"friday-memory-kid|" + bytes.fromhex(key)).hexdigest()[:8]


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def is_sealed(text) -> bool:
    return isinstance(text, str) and text.startswith(PREFIX)


def _aad(k: str, name: str) -> bytes:
    return f"{PREFIX}{k}|{name}".encode("utf-8")


def seal(key: str, name: str, text: str) -> str:
    if not valid_key(key):
        raise VaultError("Ortak hafıza anahtarı geçersiz.")
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    k, nonce = kid(key), os.urandom(12)
    box = AESGCM(bytes.fromhex(key)).encrypt(nonce, text.encode("utf-8"), _aad(k, name))
    return f"{PREFIX}{k}.{_b64(nonce)}.{_b64(box)}"


def unseal(key: str, name: str, text: str) -> str:
    if not valid_key(key):
        raise VaultError("Ortak hafıza şifreli; bu cihazda anahtarı yok. Kurulum karekodunu yeniden okut.")
    parts = text.split(".")
    if len(parts) != 4:
        raise VaultError(f"Ortak hafızadaki {name} bozuk.")
    if parts[1] != kid(key):
        raise VaultError("Ortak hafıza başka bir anahtarla şifrelenmiş. Kurulum karekodunu yeniden okut.")
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    try:
        return AESGCM(bytes.fromhex(key)).decrypt(_unb64(parts[2]), _unb64(parts[3]), _aad(parts[1], name)).decode("utf-8")
    except (InvalidTag, ValueError) as exc:
        raise VaultError(f"Ortak hafızadaki {name} açılamadı (bozuk ya da değiştirilmiş).") from exc


def open_files(key: str, files: dict) -> dict:
    """Every file of a gist, readable. Raises VaultError if one sealed file cannot be opened: the caller then
    treats the read as failed and writes NOTHING, so a wrong key can never replace the memory with an empty
    one. With a key set, unsealed files (other than README) are not ours and are ignored."""
    out = {}
    for name, text in files.items():
        if is_sealed(text):
            out[name] = unseal(key, name, text)
        elif not key or name in PLAIN_OK:
            out[name] = text
    return out


def seal_files(key: str, files: dict) -> dict:
    """Files ready to be written. None (delete) and README stay as they are."""
    if not key:
        return dict(files)
    return {n: t if t is None or n in PLAIN_OK else seal(key, n, t) for n, t in files.items()}


# ── recovery code: the key as groups a person can copy, with a check so a typo is noticed ────────────────
def recovery_code(key: str) -> str:
    raw = bytes.fromhex(key)
    text = base64.b32encode(raw + hashlib.sha256(raw).digest()[:3]).decode("ascii")
    return "-".join(text[i:i + 4] for i in range(0, len(text), 4))


def from_recovery(code: str) -> str:
    text = "".join(c for c in str(code).upper() if c.isalnum()).replace("0", "O").replace("1", "I").replace("8", "B")
    try:
        raw = base64.b32decode(text + "=" * (-len(text) % 8))
    except ValueError as exc:
        raise VaultError("Kurtarma kodu okunamadı.") from exc
    if len(raw) != 35 or hashlib.sha256(raw[:32]).digest()[:3] != raw[32:]:
        raise VaultError("Kurtarma kodu yanlış ya da eksik.")
    return raw[:32].hex()
