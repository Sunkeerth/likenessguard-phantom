"""
Post-quantum signing — ML-DSA-65 (FIPS 204, the standardized name for
CRYSTALS-Dilithium at NIST security level 3).

Why this exists: PHANTOM's Layer 6 signature was pure Ed25519. Ed25519 is
fast and universally supported, but it's a classical elliptic-curve scheme —
broken outright by Shor's algorithm on a sufficiently large quantum computer.
The paper's own limitations section flags this and names CRYSTALS-Dilithium
as the planned fix. This module adds it as a second, independent signature
over the same manifest bytes (a "hybrid" signature) rather than replacing
Ed25519: if a quantum computer someday breaks Ed25519, ML-DSA still holds,
and if any (so far undiscovered) flaw is found in ML-DSA's assumptions,
Ed25519 still holds. Both must break for the certificate to be forgeable.

Library: `pqcrypto` (PyPI) — Python bindings to the PQClean reference
implementations of the NIST-standardized post-quantum algorithms. Ships
prebuilt wheels (no C compiler needed) and its sign/verify functions work
directly on plain `bytes` keys, which is what lets this mirror signing.py's
key-persistence pattern exactly.

Key management mirrors signing.py: a keypair is generated once and persisted
under storage_dir/keys; in production set PQ_SIGNING_KEY_PATH to a key kept
in a proper secrets manager, same as SIGNING_KEY_PATH for the Ed25519 key.
"""
from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

from pqcrypto.sign.ml_dsa_65 import keygen, sign, verify

from ..config import settings

ALGORITHM = "ML-DSA-65"  # FIPS 204 / CRYSTALS-Dilithium, NIST security level 3


@lru_cache
def _keypair() -> tuple[bytes, bytes]:
    """Load the ML-DSA-65 keypair, or generate one for development."""
    pk_path = Path(settings.pq_signing_key_path or Path(settings.storage_dir, "keys", "pq_signing_key.pk"))
    sk_path = pk_path.with_suffix(".sk")
    if pk_path.exists() and sk_path.exists():
        return pk_path.read_bytes(), sk_path.read_bytes()
    if settings.is_production:
        raise RuntimeError("PQ_SIGNING_KEY_PATH is not set / files missing — required in production")
    pk, sk = keygen()
    pk_path.parent.mkdir(parents=True, exist_ok=True)
    pk_path.write_bytes(bytes(pk))
    sk_path.write_bytes(bytes(sk))
    sk_path.chmod(0o600)
    return bytes(pk), bytes(sk)


def public_key_pq() -> bytes:
    """Server ML-DSA-65 public key, raw bytes (for verification / publishing)."""
    return _keypair()[0]


def public_key_pq_b64() -> str:
    """Server ML-DSA-65 public key, base64 — published alongside the Ed25519 key."""
    return base64.b64encode(public_key_pq()).decode()


def sign_pq(data: bytes) -> str:
    """Sign raw bytes with ML-DSA-65; returns the base64 signature."""
    _, sk = _keypair()
    return base64.b64encode(sign(sk, data)).decode()


def verify_pq(data: bytes, signature_b64: str) -> bool:
    """True if `signature_b64` is a valid ML-DSA-65 signature over `data`."""
    try:
        verify(public_key_pq(), data, base64.b64decode(signature_b64))
        return True
    except Exception:
        return False
