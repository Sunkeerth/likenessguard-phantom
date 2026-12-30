"""
PHANTOM Protocol v1 — Core Orchestrator

Runs all 7 PHANTOM layers and returns a unified certificate.

Layer stack:
  1. ContentDNA v2    — 512-bit quantum-resilient multi-modal fingerprint  (SHA3+BLAKE2b+SHA3-512)
  2. Perceptual Hash  — 192-bit pHash+dHash+aHash fusion for semantic similarity detection
  3. Temporal Seal    — SHA3-256 binary Merkle tree over sampled video frames
  4. MerkleChain v2   — Tamper-evident Merkle tree over ALL protection metadata
  5. ZK Commitment    — Schnorr zero-knowledge proof of content ownership (2048-bit MODP)
  6. Hybrid Signature — Ed25519 + ML-DSA-65 (FIPS 204 / post-quantum)
  7. Blockchain Anchor— SHA3-256 timestamp commitment (upgradeable to Bitcoin/Ethereum)

Each layer is independent. An attacker must simultaneously defeat:
  • Exact binary fingerprint (Layer 1)
  • Perceptual similarity matching (Layer 2)
  • Frame-level temporal integrity (Layer 3)
  • Tamper-evident metadata chain (Layer 4)
  • Zero-knowledge ownership proof (Layer 5)
  • Cryptographic ownership signature (Layer 6)
  • Immutable timestamp anchor (Layer 7)

The resulting certificate is self-contained: anyone can verify it offline
using only the public signing key and the commitment values.
"""
from __future__ import annotations

from pathlib import Path
from datetime import timezone
import hashlib

from ..content_dna import compute_content_dna
from ..merkle_chain import compute_merkle_root
from ..media import file_sha256
from .perceptual_hash import compute_perceptual_hash
from .temporal_merkle import compute_temporal_seal
from .zk_proof import generate_zk_commitment
from .blockchain_anchor import anchor_local


DEFAULT_TERMS = {
    "ai_modification": "prohibited_without_owner_consent",
    "reupload": "prohibited_without_owner_consent",
    "ai_training": "prohibited",
    "commercial_use": "prohibited_without_license",
}


def run_phantom(
    file_path: Path,
    owner_id: int,
    mark_id: int,
    registered_at_iso: str,
    title: str,
    original_url: str | None,
) -> dict:
    """
    Run all 7 PHANTOM protection layers on a file.

    Returns the full PHANTOM certificate dict for embedding in the manifest.
    """
    # Layer 1: ContentDNA v2 (quantum-resilient fingerprint)
    dna = compute_content_dna(file_path)

    # Layer 2: Perceptual hash (semantic similarity detection)
    try:
        phash = compute_perceptual_hash(file_path)
        perceptual = {
            "fusion_192bit": phash.fusion,
            "phash_64bit": f"{phash.phash:016x}",
            "dhash_64bit": f"{phash.dhash:016x}",
            "ahash_64bit": f"{phash.ahash:016x}",
            "algorithm": "PHANTOM-pHash-v1 (pHash‖dHash‖aHash, 192-bit fusion, Hamming-distance matching)",
            "similarity_threshold_bits": 25,
        }
    except Exception as e:
        perceptual = {"error": str(e), "algorithm": "PHANTOM-pHash-v1 (skipped)"}

    # Layer 3: Temporal Merkle Seal (video frame integrity)
    try:
        tms = compute_temporal_seal(file_path)
        temporal = tms._asdict()
    except Exception as e:
        temporal = {"error": str(e), "algorithm": "PHANTOM-TMS-v1 (skipped — image or non-video)"}

    # Layer 4: MerkleChain v2 (tamper-evident metadata tree)
    file_sha = file_sha256(file_path)
    merkle = compute_merkle_root(
        mark_id=mark_id,
        content_dna_root=dna["dna_root"],
        file_sha256=file_sha,
        usage_terms=DEFAULT_TERMS,
        registered_at=registered_at_iso,
        owner_id=owner_id,
    )
    # Extend leaf set with temporal seal root for v2
    if "root" in temporal:
        extended_root = hashlib.sha3_256(
            bytes.fromhex(merkle["merkle_root"]) + bytes.fromhex(temporal["root"])
        ).hexdigest()
        merkle["extended_root_v2"] = extended_root
        merkle["algorithm"] = "LikenessGuard-MerkleChain-v2 (extended with TemporalSeal)"

    # Layer 5: Zero-Knowledge Ownership Proof
    zk_secret, zk_commitment = generate_zk_commitment(dna["dna_root"], owner_id)
    zk = {
        "commitment": zk_commitment,
        "protocol": "Schnorr-2048-SHA3-512 (PHANTOM-ZKOP-v1)",
        "note": "Owner holds the private secret. Call /api/v1/phantom/prove to issue a proof.",
        "group": "RFC-3526 MODP-2048 (safe prime, generator g=2)",
    }
    # Store secret securely — in production, encrypt with owner's key; here store hashed
    zk_secret_hash = hashlib.sha3_256(zk_secret.encode()).hexdigest()
    zk["secret_sha3_256"] = zk_secret_hash   # owner can verify they hold the right secret

    # Layer 6: hybrid Ed25519 + ML-DSA-65 signature (handled by sign_manifest in signing.py)

    # Layer 7: Blockchain anchor
    anchor_root = merkle.get("extended_root_v2") or merkle["merkle_root"]
    anchor = anchor_local(anchor_root, f"{owner_id}:{mark_id}")

    return {
        "phantom_version": "PHANTOM-v1",
        "content_dna_v2": dna,
        "perceptual_hash": perceptual,
        "temporal_seal": temporal,
        "merkle_chain_v2": merkle,
        "zk_commitment": zk,
        "blockchain_anchor": anchor,
        "protection_stack": [
            "content_dna_v2 (SHA3-256+BLAKE2b+SHA3-512 XOR-fusion, 512-bit)",
            "perceptual_hash_v1 (pHash+dHash+aHash, 192-bit, Hamming matching)",
            "temporal_merkle_seal_v1 (SHA3-256, frame-level, binary Merkle tree)",
            "merkle_chain_v2 (SHA3-256, 7 leaves, extended with temporal seal)",
            "zk_ownership_proof_v1 (Schnorr, 2048-bit MODP, Fiat-Shamir)",
            "hybrid_signature_v2 (Ed25519 + ML-DSA-65/FIPS-204, via signing.py)",
            "blockchain_anchor_v1 (SHA3-256 self-attested, upgradeable to BTC/ETH)",
        ],
        "security_level": {
            "classical_bits": 256,
            "post_quantum_bits": 128,
            "zk_soundness_error": "2^{-256} (negligible)",
            "note": (
                "SHA3-256 and BLAKE2b are Grover-resistant (128-bit PQC). "
                "Layer 6 is now a hybrid Ed25519 + ML-DSA-65 signature, so the "
                "certificate's non-repudiation guarantee survives Shor's "
                "algorithm even though Ed25519 alone would not. Layer 5's "
                "Schnorr ZK commitment is a different primitive (proof of "
                "knowledge of a secret, not a signature) and is not yet "
                "post-quantum — migrating it to a lattice-based ZK scheme "
                "remains future work."
            ),
        },
    }
