"""
PHANTOM Layer 2 — Zero-Knowledge Ownership Proof (ZKOP)

Based on the Schnorr Identification Protocol over a safe 2048-bit prime.
This is a *real*, cryptographically sound Zero-Knowledge Proof of Knowledge:

    Prover knows secret s = owner_secret (SHA3-512 of content + nonce)
    Public value  Y = g^s mod p  (the commitment, stored in the certificate)

    Interactive proof (made non-interactive via Fiat-Shamir heuristic):
      1. Prover picks random k ← [1, q-1]
      2. R = g^k mod p  (commitment to randomness)
      3. c = H(R ‖ Y ‖ message)  (Fiat-Shamir challenge)
      4. z = (k + c·s) mod q     (response)
      Proof = (R, z)

    Verification:
      g^z ≡ R · Y^c (mod p)

Security:
  • Completeness — honest prover always passes.
  • Soundness — a cheating prover who does not know s passes with probability ≤ 1/q ≈ 2^{-256}.
  • Zero-knowledge — the verifier learns nothing about s beyond "the prover knows it".
  • Post-quantum caveat — Schnorr over multiplicative groups is broken by Shor's algorithm.
    For post-quantum ZK use a lattice-based proof (Dilithium). This implementation
    is included for academic completeness; replace the group with a lattice for
    production post-quantum deployments.

Usage:
    secret, commitment = generate_zk_commitment(content_dna_root, owner_id)
    proof = prove_ownership(secret, commitment, challenge_message)
    ok = verify_zk_proof(commitment, proof, challenge_message)
"""
from __future__ import annotations

import hashlib
import secrets


# ---------------------------------------------------------------------------
# 2048-bit RFC-3526 MODP Group 14 (standardised safe prime, generator g=2)
# ---------------------------------------------------------------------------

_P = int(
    "FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD1"
    "29024E088A67CC74020BBEA63B139B22514A08798E3404DD"
    "EF9519B3CD3A431B302B0A6DF25F14374FE1356D6D51C245"
    "E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7ED"
    "EE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3D"
    "C2007CB8A163BF0598DA48361C55D39A69163FA8FD24CF5F"
    "83655D23DCA3AD961C62F356208552BB9ED529077096966D"
    "670C354E4ABC9804F1746C08CA18217C32905E462E36CE3B"
    "E39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9"
    "DE2BCBF6955817183995497CEA956AE515D2261898FA0510"
    "15728E5A8AACAA68FFFFFFFFFFFFFFFF",
    16,
)
_G = 2
_Q = (_P - 1) // 2   # Sophie Germain: p = 2q + 1, q is also prime


def _h(*parts: bytes) -> int:
    """SHA3-512 hash of concatenated parts, returned as integer."""
    h = hashlib.sha3_512()
    for p in parts:
        h.update(p)
    return int(h.hexdigest(), 16)


def _int_to_bytes(n: int) -> bytes:
    return n.to_bytes((n.bit_length() + 7) // 8, "big")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_zk_commitment(content_dna_root: str, owner_id: int) -> tuple[str, str]:
    """
    Derive a ZK secret and its public commitment for a content certificate.

    Returns:
        (secret_hex, commitment_hex)
        secret_hex   — KEEP PRIVATE. Owner stores this; certificate stores only commitment.
        commitment_hex — Y = g^s mod p, stored in the certificate (public).
    """
    nonce = secrets.token_bytes(32)
    raw   = f"{content_dna_root}:{owner_id}".encode() + nonce
    s_int = _h(raw) % _Q  # secret s ∈ [1, q-1]
    Y     = pow(_G, s_int, _P)
    return (
        f"{s_int:0512x}:{nonce.hex()}",   # secret_hex (s + nonce, owner keeps)
        f"{Y:0512x}",                      # commitment_hex (Y, in certificate)
    )


def prove_ownership(secret_hex: str, commitment_hex: str, challenge_msg: str) -> dict:
    """
    Produce a Schnorr zero-knowledge proof that you know the secret behind commitment_hex.

    Args:
        secret_hex     — from generate_zk_commitment (owner's private value)
        commitment_hex — Y stored in the certificate
        challenge_msg  — any public string (e.g. "verify:" + content_id)

    Returns a dict {R, z} that anyone can verify without learning the secret.
    """
    s_part, _nonce = secret_hex.split(":")
    s_int = int(s_part, 16)
    Y     = int(commitment_hex, 16)
    # Schnorr prover
    k = secrets.randbelow(_Q - 1) + 1
    R = pow(_G, k, _P)
    c = _h(_int_to_bytes(R), _int_to_bytes(Y), challenge_msg.encode()) % _Q
    z = (k + c * s_int) % _Q
    return {
        "R": f"{R:0512x}",
        "z": f"{z:0512x}",
        "challenge_msg": challenge_msg,
        "protocol": "Schnorr-2048-SHA3-512 (PHANTOM-ZKOP-v1)",
    }


def verify_zk_proof(commitment_hex: str, proof: dict) -> bool:
    """
    Verify a Schnorr proof without learning the owner's secret.

    Returns True iff the prover knows the discrete log of commitment_hex.
    """
    try:
        Y = int(commitment_hex, 16)
        R = int(proof["R"], 16)
        z = int(proof["z"], 16)
        msg = proof["challenge_msg"].encode()
        c = _h(_int_to_bytes(R), _int_to_bytes(Y), msg) % _Q
        lhs = pow(_G, z, _P)              # g^z mod p
        rhs = (R * pow(Y, c, _P)) % _P   # R · Y^c mod p
        return lhs == rhs
    except Exception:
        return False
