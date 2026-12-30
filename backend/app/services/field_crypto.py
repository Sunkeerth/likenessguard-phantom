"""
Field-level encryption at rest — for the user and owner data stored in
Postgres that's never looked up by value (names, notes, device tokens,
signatures): encrypted the moment it's written, decrypted only for the
instant a request actually needs to read it back.

Nothing can honestly be called "unhackable" — this doesn't claim that. What
it does: even a full copy of the database (a backup leak, a misconfigured
read replica, a stolen disk snapshot) is useless without FIELD_ENCRYPTION_KEY,
which never lives in the database itself. That key still has to live
somewhere (an env var / secrets manager) — this moves the attack surface
from "read the DB" to "read the DB *and* the key store," it doesn't remove
the need to protect the key store too.

Cascade (double) encryption: AES-256-GCM, then ChaCha20-Poly1305, with two
independently derived keys. Both are already-trusted, widely-analyzed AEAD
ciphers — this isn't "stronger crypto," it's two independent locks on the
same door, so a future break in one algorithm alone still leaves the data
covered by the other. Each ciphertext is self-contained (salt + both nonces
travel with it) and base64-encoded so it fits in an ordinary text column —
no schema change, no separate key-per-row table to manage.
"""
from __future__ import annotations

import base64
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from ..config import settings

_SALT_LEN = 16
_NONCE_LEN = 12


def zero(buf: bytearray) -> None:
    """Best-effort scrub of a mutable buffer. CPython can still have made
    copies elsewhere (the OS swapping a page, a core dump) this can't reach —
    it shrinks the window plaintext key material is exposed for, it doesn't
    guarantee erasure. Mutable bytearrays are the only thing worth scrubbing
    at all: Python's immutable bytes/str may be interned or referenced
    elsewhere, so overwriting them is not meaningful."""
    for i in range(len(buf)):
        buf[i] = 0


def _derive_keys(passphrase: str, salt: bytes) -> tuple[bytes, bytes]:
    """One scrypt derivation, split into two independent 32-byte sub-keys —
    one per cipher layer, so a compromise of one layer's key says nothing
    about the other's."""
    material = bytearray(Scrypt(salt=salt, length=64, n=2**14, r=8, p=1).derive(passphrase.encode()))
    try:
        return bytes(material[:32]), bytes(material[32:])
    finally:
        zero(material)


def encrypt_field(plaintext: str) -> str:
    """Encrypt one value for storage. Returns base64 text, safe for any
    existing String/Text column."""
    salt = os.urandom(_SALT_LEN)
    key1, key2 = _derive_keys(settings.field_encryption_key, salt)
    nonce1, nonce2 = os.urandom(_NONCE_LEN), os.urandom(_NONCE_LEN)
    layer1 = AESGCM(key1).encrypt(nonce1, plaintext.encode(), None)
    layer2 = ChaCha20Poly1305(key2).encrypt(nonce2, layer1, None)
    return base64.b64encode(salt + nonce1 + nonce2 + layer2).decode()


def decrypt_field(stored: str) -> str:
    """Reverse of encrypt_field. Raises ValueError/InvalidTag on tampered
    or wrong-key data rather than silently returning garbage."""
    blob = base64.b64decode(stored)
    salt = blob[:_SALT_LEN]
    nonce1 = blob[_SALT_LEN:_SALT_LEN + _NONCE_LEN]
    nonce2 = blob[_SALT_LEN + _NONCE_LEN:_SALT_LEN + 2 * _NONCE_LEN]
    ciphertext = blob[_SALT_LEN + 2 * _NONCE_LEN:]
    key1, key2 = _derive_keys(settings.field_encryption_key, salt)
    layer1 = ChaCha20Poly1305(key2).decrypt(nonce2, ciphertext, None)
    return AESGCM(key1).decrypt(nonce1, layer1, None).decode()
