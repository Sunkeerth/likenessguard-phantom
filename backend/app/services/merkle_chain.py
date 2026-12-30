"""
MerkleChain™ — tamper-evident Merkle tree over a content manifest.

A LikenessGuard ownership certificate is only as strong as the proof
that ALL protection layers are present and consistent. MerkleChain
solves this by hashing every protection layer into a Merkle tree.

  Leaf 0  mark_id          (invisible watermark identifier)
  Leaf 1  content_dna_root (ContentDNA™ 512-bit fingerprint)
  Leaf 2  file_sha256      (original file hash)
  Leaf 3  usage_terms      (owner's AI/reuse policy)
  Leaf 4  registered_at    (ISO-8601 timestamp)
  Leaf 5  owner_id         (account identifier)

Properties:
  • Tamper-evident  — changing any leaf invalidates the Merkle root.
  • Blockchain-ready— roots can be anchored to any public blockchain
                      (OpenTimestamps, Ethereum, etc.) for independent
                      timestamp proof.
  • Quantum-resilient — every hash uses SHA3-256 (128-bit PQC security).
  • Zero-dependency — pure Python standard library only.

The Merkle root is embedded in every ownership certificate, so a verifier
can recompute it from the public fields and compare without trusting any
LikenessGuard server.
"""
from __future__ import annotations

import hashlib
import json
from typing import Sequence


# ---------------------------------------------------------------------------
# Internal tree builder
# ---------------------------------------------------------------------------

def _node(left: bytes, right: bytes) -> bytes:
    """SHA3-256 of left‖right — the standard Merkle node function."""
    return hashlib.sha3_256(left + right).digest()


def _leaf(value: str | dict | int | float | None) -> bytes:
    """Hash a manifest field into a 32-byte leaf."""
    if isinstance(value, (dict, list)):
        raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    else:
        raw = str(value).encode()
    return hashlib.sha3_256(raw).digest()


def build_tree(leaves: Sequence[bytes]) -> tuple[bytes, list[list[bytes]]]:
    """
    Build a complete binary Merkle tree from `leaves`.

    Returns:
        (root, layers) — root is 32 bytes; layers[0] = leaf hashes, layers[-1] = [root].
    """
    if not leaves:
        return hashlib.sha3_256(b"\x00empty").digest(), []

    layer: list[bytes] = list(leaves)
    layers: list[list[bytes]] = [layer]

    while len(layer) > 1:
        if len(layer) % 2 == 1:
            layer = layer + [layer[-1]]  # duplicate last leaf on odd rows
        layer = [_node(layer[i], layer[i + 1]) for i in range(0, len(layer), 2)]
        layers.append(layer)

    return layer[0], layers


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

LEAF_LABELS = [
    "mark_id",
    "content_dna_root",
    "file_sha256",
    "usage_terms",
    "registered_at",
    "owner_id",
]


def compute_merkle_root(
    *,
    mark_id: int,
    content_dna_root: str,
    file_sha256: str,
    usage_terms: dict,
    registered_at: str,
    owner_id: int,
) -> dict:
    """
    Compute the MerkleChain root for a content manifest.

    Returns a dict suitable for embedding in `manifest["merkle_chain"]`.
    """
    leaves = [
        _leaf(mark_id),
        _leaf(content_dna_root),
        _leaf(file_sha256),
        _leaf(usage_terms),
        _leaf(registered_at),
        _leaf(owner_id),
    ]
    root, _ = build_tree(leaves)

    return {
        "merkle_root": root.hex(),
        "leaf_labels": LEAF_LABELS,
        "leaf_count": len(leaves),
        "algorithm": "LikenessGuard-MerkleChain-v1 (SHA3-256, binary Merkle tree, blockchain-ready)",
    }


def verify_merkle_root(
    *,
    mark_id: int,
    content_dna_root: str,
    file_sha256: str,
    usage_terms: dict,
    registered_at: str,
    owner_id: int,
    expected_root: str,
) -> bool:
    """Recompute and compare the Merkle root — returns True if the manifest is intact."""
    result = compute_merkle_root(
        mark_id=mark_id,
        content_dna_root=content_dna_root,
        file_sha256=file_sha256,
        usage_terms=usage_terms,
        registered_at=registered_at,
        owner_id=owner_id,
    )
    return hashlib.compare_digest(result["merkle_root"], expected_root.lower())
