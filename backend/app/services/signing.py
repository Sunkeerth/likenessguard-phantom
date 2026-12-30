"""
Signed ownership certificates (manifests).

When content is protected we issue a small JSON manifest — who registered
it, when, the file hashes, the mark id, and the owner's usage terms
("no AI modification without my consent") — and sign it with the server's
Ed25519 private key. Anyone can verify it with the public key published at
/.well-known/likenessguard-signing-key.pem, so the certificate can be shown
to platforms, courts or AI companies and checked independently.

This follows the same idea as C2PA Content Credentials (signed provenance).
Next step for interoperability: also embed a C2PA manifest in the file with
the c2pa-python SDK and a certificate from a trusted CA.

Key management: in production set SIGNING_KEY_PATH to a key kept in a
secrets manager / KMS. In development a key is generated automatically.
"""
from __future__ import annotations

import base64
import json
from functools import lru_cache
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from ..config import settings


def canonical_json(data: dict) -> bytes:
    """Deterministic JSON bytes (sorted keys, no spaces) — what actually gets signed."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


@lru_cache
def _private_key() -> Ed25519PrivateKey:
    """Load the signing key, or create one for development."""
    path = Path(settings.signing_key_path or Path(settings.storage_dir, "keys", "signing_key.pem"))
    if path.exists():
        key = serialization.load_pem_private_key(path.read_bytes(), password=None)
        if not isinstance(key, Ed25519PrivateKey):
            raise RuntimeError("SIGNING_KEY_PATH must be an Ed25519 private key")
        return key
    if settings.is_production:
        raise RuntimeError("SIGNING_KEY_PATH is not set / file missing — required in production")
    path.parent.mkdir(parents=True, exist_ok=True)
    key = Ed25519PrivateKey.generate()
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
    path.chmod(0o600)
    return key


def public_key() -> Ed25519PublicKey:
    """Server public key (for verification)."""
    return _private_key().public_key()


def public_key_pem() -> str:
    """Public key as PEM text, published for third-party verification."""
    return public_key().public_bytes(serialization.Encoding.PEM,
                                     serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def sign_manifest(manifest: dict) -> str:
    """Sign a manifest with a hybrid Ed25519 + ML-DSA-65 (post-quantum) signature.

    Returns one opaque base64 string carrying both signatures over the same
    canonical bytes. Either alone would be forgeable if its own assumption
    breaks (Shor's algorithm for Ed25519; an unforeseen lattice attack for
    ML-DSA) — a forger needs to break both at once. See pq_signing.py.
    """
    from .pq_signing import sign_pq  # local import: keeps pqcrypto optional at module load

    data = canonical_json(manifest)
    ed25519_sig = base64.b64encode(_private_key().sign(data)).decode()
    bundle = {"v": 2, "ed25519": ed25519_sig, "ml_dsa_65": sign_pq(data)}
    return base64.b64encode(json.dumps(bundle, separators=(",", ":")).encode()).decode()


def verify_manifest(manifest: dict, signature_b64: str) -> bool:
    """True if `signature_b64` is a valid server signature over exactly this manifest.

    Accepts both the current hybrid format and a legacy plain-Ed25519 base64
    signature (from certificates issued before the post-quantum layer was
    added), so older certificates stay verifiable.
    """
    data = canonical_json(manifest)
    try:
        raw = base64.b64decode(signature_b64)
    except ValueError:
        return False

    try:
        bundle = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        bundle = None

    if isinstance(bundle, dict) and "ed25519" in bundle:
        from .pq_signing import verify_pq

        try:
            public_key().verify(base64.b64decode(bundle["ed25519"]), data)
        except (InvalidSignature, ValueError):
            return False
        return verify_pq(data, bundle.get("ml_dsa_65", ""))

    # Legacy format: signature_b64 is the raw Ed25519 signature bytes, base64-encoded.
    try:
        public_key().verify(raw, data)
        return True
    except InvalidSignature:
        return False
