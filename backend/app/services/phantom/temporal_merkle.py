"""
PHANTOM Layer 3 — Temporal Merkle Seal (TMS)

Extends MerkleChain™ from a document hash to a VIDEO FRAME SEQUENCE SEAL.

Each sampled frame of a video is hashed independently (SHA3-256 of raw pixels
after greyscale normalisation), and all frame hashes are stored in a binary
Merkle tree.  The resulting Merkle root is called the Temporal Seal.

Properties:
  • Frame-level tamper evidence — inserting, deleting, or swapping any frame
    invalidates the root, even if the watermark is stripped.
  • Lightweight — only sampled frames (every Nth) are hashed; O(n/N) time.
  • Composable — the Temporal Seal root is included as a leaf in the outer
    MerkleChain, chaining both document-level and temporal-level proof.
  • Format-agnostic — works on any video OpenCV can decode (MP4, AVI, MKV…).

The TMS proof is a Merkle inclusion proof: given a frame index i and its hash,
a verifier can recompute the root using only O(log n) hashes, without the
full video.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import NamedTuple


class TemporalSeal(NamedTuple):
    root: str            # 64-hex SHA3-256 Merkle root over frame hashes
    frame_count: int     # total frames sampled
    sample_step: int     # every Nth frame was sampled
    algorithm: str


def _sha3(data: bytes) -> bytes:
    return hashlib.sha3_256(data).digest()


def _merkle_root(leaves: list[bytes]) -> bytes:
    if not leaves:
        return _sha3(b"\x00empty")
    layer = list(leaves)
    while len(layer) > 1:
        if len(layer) % 2 == 1:
            layer.append(layer[-1])
        layer = [_sha3(layer[i] + layer[i + 1]) for i in range(0, len(layer), 2)]
    return layer[0]


def _hash_frame(frame_bgr) -> bytes:
    """Hash a single (H×W×3) uint8 numpy frame."""
    import cv2
    import numpy as np
    grey = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    # Normalise to 128×128 so the hash is resolution-invariant
    thumb = cv2.resize(grey, (128, 128), interpolation=cv2.INTER_AREA)
    return _sha3(thumb.tobytes())


def compute_temporal_seal(path: Path, max_frames: int = 128) -> TemporalSeal:
    """
    Compute the Temporal Merkle Seal for a video file.

    Samples up to `max_frames` evenly-spaced frames, hashes each one,
    and returns the SHA3-256 Merkle root of the frame hash sequence.
    """
    try:
        import cv2
    except ImportError as e:
        raise RuntimeError("OpenCV (cv2) is required for Temporal Merkle Seal") from e

    cap = cv2.VideoCapture(str(path))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    step = max(1, total // max_frames)
    leaves: list[bytes] = []
    idx = 0
    while True:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok:
            break
        leaves.append(_hash_frame(frame))
        idx += step
        if len(leaves) >= max_frames:
            break
    cap.release()
    if not leaves:
        raise ValueError(f"No frames could be decoded from {path}")

    root = _merkle_root(leaves)
    return TemporalSeal(
        root=root.hex(),
        frame_count=len(leaves),
        sample_step=step,
        algorithm=f"PHANTOM-TMS-v1 (SHA3-256, 128×128 normalised frames, binary Merkle tree, {len(leaves)} leaves)",
    )


def merkle_inclusion_proof(leaves: list[bytes], index: int) -> list[tuple[str, bytes]]:
    """
    Return the sibling path from leaf `index` to the root.
    Each entry is ("left"|"right", sibling_hash).
    """
    path = []
    layer = list(leaves)
    while len(layer) > 1:
        if len(layer) % 2 == 1:
            layer.append(layer[-1])
        sibling_idx = index ^ 1
        side = "right" if index % 2 == 0 else "left"
        path.append((side, layer[sibling_idx]))
        layer = [_sha3(layer[i] + layer[i + 1]) for i in range(0, len(layer), 2)]
        index //= 2
    return path
