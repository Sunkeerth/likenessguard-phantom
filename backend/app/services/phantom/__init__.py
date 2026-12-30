"""PHANTOM Protocol — 7-layer post-quantum digital content protection."""
from .phantom_core import run_phantom
from .perceptual_hash import compute_perceptual_hash, PerceptualHash
from .temporal_merkle import compute_temporal_seal, TemporalSeal
from .zk_proof import generate_zk_commitment, prove_ownership, verify_zk_proof
from .blockchain_anchor import anchor_local, anchor_opentimestamps

__all__ = [
    "run_phantom",
    "compute_perceptual_hash", "PerceptualHash",
    "compute_temporal_seal", "TemporalSeal",
    "generate_zk_commitment", "prove_ownership", "verify_zk_proof",
    "anchor_local", "anchor_opentimestamps",
]
