"""
Content fingerprinting — recognise an owner's ORIGINAL video/image even after
someone re-encodes, resizes, recolours slightly, mirrors, or AI-edits part of it.

Technique: perceptual hash (pHash) per frame
  1. greyscale, resize to 32×32
  2. 2-D DCT, keep the 8×8 lowest frequencies (overall structure, not detail)
  3. bit = 1 if coefficient > median → 64-bit fingerprint

Small edits (a swapped face, an added object, new text) change high-frequency
detail but barely move the low-frequency structure, so the edited frame still
lands within a few bits of the original — that is exactly what lets us link
a modified repost back to its source.

Storage trick: bits are stored as ±1 vectors in Qdrant with DOT distance.
For ±1 vectors, dot = 64 − 2·hamming, so a vector search IS a Hamming search,
and it scales to millions of frames.

Known limits: heavy cropping, letterboxing or picture-in-picture shift the
structure and can defeat pHash. Upgrade path: add a deep embedding (e.g.
CLIP / SSCD copy-detection model) as a second vector on the same points.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from functools import lru_cache

import cv2
import numpy as np
from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

from ..config import settings

HASH_BITS = 64


def phash(frame_bgr: np.ndarray) -> np.ndarray:
    """64-bit perceptual hash of a frame, returned as a bool array of length 64."""
    grey = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY) if frame_bgr.ndim == 3 else frame_bgr
    small = cv2.resize(grey, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
    low = cv2.dct(small)[:8, :8].flatten()
    return low > np.median(low[1:])  # skip DC term when picking the median


def to_vector(bits: np.ndarray) -> list[float]:
    """Bits → ±1 floats so that Qdrant's dot product equals 64 − 2·Hamming."""
    return np.where(bits, 1.0, -1.0).astype(np.float32).tolist()


def hamming_to_score(max_hamming: int) -> float:
    """Minimum dot-product score equivalent to `max_hamming` differing bits."""
    return float(HASH_BITS - 2 * max_hamming)


def score_to_similarity(score: float) -> float:
    """Dot score → 0..1 similarity (1 = identical fingerprints)."""
    return (score + HASH_BITS) / (2 * HASH_BITS)


@dataclass
class FrameHit:
    """A suspicious frame matched to a frame of a registered original."""

    owner_id: str
    content_id: str
    frame_idx: int
    timestamp: float
    score: float  # dot score, 64 = identical
    mirrored: bool  # True if the repost was horizontally flipped


class FingerprintStore:
    """Qdrant collection of frame fingerprints for all registered originals."""

    def __init__(self, client: QdrantClient, collection: str) -> None:
        """Bind to the collection, creating it if needed."""
        self.client, self.collection = client, collection
        if not client.collection_exists(collection):
            client.create_collection(collection, vectors_config=qm.VectorParams(size=HASH_BITS,
                                                                                distance=qm.Distance.DOT))

    def add_frames(self, owner_id: str, content_id: str, frames: list[tuple[int, float, np.ndarray]]) -> None:
        """Store fingerprints. `frames` = [(frame_idx, timestamp, hash_bits), …]."""
        points = [qm.PointStruct(id=str(uuid.uuid4()), vector=to_vector(bits),
                                 payload={"owner_id": owner_id, "content_id": content_id,
                                          "frame_idx": idx, "ts": ts})
                  for idx, ts, bits in frames]
        for i in range(0, len(points), 256):
            self.client.upsert(self.collection, points=points[i:i + 256])

    def search(self, frame_bgr: np.ndarray, max_hamming: int, limit: int = 3) -> list[FrameHit]:
        """Find original frames matching this frame (also tries the mirrored frame)."""
        hits: list[FrameHit] = []
        for mirrored, img in ((False, frame_bgr), (True, cv2.flip(frame_bgr, 1))):
            res = self.client.query_points(self.collection, query=to_vector(phash(img)), limit=limit,
                                           score_threshold=hamming_to_score(max_hamming))
            hits += [FrameHit(p.payload["owner_id"], p.payload["content_id"], int(p.payload["frame_idx"]),
                              float(p.payload["ts"]), float(p.score), mirrored) for p in res.points]
        return sorted(hits, key=lambda h: -h.score)

    def nearest_in_content(self, frame_bgr: np.ndarray, content_id: str) -> FrameHit | None:
        """Closest keyframe of ONE known original (used when the watermark already identified it)."""
        flt = qm.Filter(must=[qm.FieldCondition(key="content_id", match=qm.MatchValue(value=content_id))])
        best: FrameHit | None = None
        for mirrored, img in ((False, frame_bgr), (True, cv2.flip(frame_bgr, 1))):
            res = self.client.query_points(self.collection, query=to_vector(phash(img)), query_filter=flt, limit=1)
            for p in res.points:
                if best is None or p.score > best.score:
                    best = FrameHit(p.payload["owner_id"], p.payload["content_id"], int(p.payload["frame_idx"]),
                                    float(p.payload["ts"]), float(p.score), mirrored)
        return best

    def delete_content(self, content_id: str) -> None:
        """Remove every fingerprint of one original."""
        self.client.delete(self.collection, points_selector=qm.FilterSelector(filter=qm.Filter(
            must=[qm.FieldCondition(key="content_id", match=qm.MatchValue(value=content_id))])))


@lru_cache
def get_fingerprint_store() -> FingerprintStore:
    """Process-wide store; shares the Qdrant client with the face store."""
    from .vector_store import get_vector_store

    return FingerprintStore(get_vector_store().client, "content_frames")
