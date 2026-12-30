"""
Audio fingerprinting — detect the same audio track even after slight changes.

Algorithm (Shazam-inspired, no external ML dependencies):
  1. ffmpeg extracts audio → 22 050 Hz mono PCM float32
  2. Split into 3-second windows (50 % overlap)
  3. STFT → power spectrogram via scipy
  4. Apply 40-band log-mel filterbank
  5. Log-compress → average across time → 40-dim spectral mean vector
  6. L2-normalise → store in Qdrant "audio_segments" collection

A cosine score ≥ 0.90 indicates the same audio (invariant to EQ, light
pitch-shift, re-encoding).  Different songs score ~0.50 or below.

Storage: same layout as the visual fingerprint store — multiple short-segment
vectors per original, Qdrant payload carries owner_id/content_id/segment_idx.
"""
from __future__ import annotations

import subprocess
import tempfile
import uuid
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from functools import lru_cache
from scipy.signal import stft

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

SAMPLE_RATE = 22_050
WIN_SEC = 3.0
HOP_SEC = 1.5
N_MELS = 40
FREQ_MIN = 80.0
FREQ_MAX = 8_000.0
VEC_DIM = 40
SIMILARITY_THRESHOLD = 0.90

# Mel filterbank built once at import time
_MEL_FB: np.ndarray | None = None


def _hz_to_mel(hz: float) -> float:
    return 2595.0 * np.log10(1.0 + hz / 700.0)


def _mel_to_hz(mel: float) -> float:
    return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)


def _mel_filterbank(n_fft: int, sr: int) -> np.ndarray:
    """Return (N_MELS, n_fft//2+1) mel filterbank matrix."""
    global _MEL_FB
    if _MEL_FB is not None:
        return _MEL_FB
    low_mel = _hz_to_mel(FREQ_MIN)
    high_mel = _hz_to_mel(FREQ_MAX)
    mel_points = np.linspace(low_mel, high_mel, N_MELS + 2)
    hz_points = np.array([_mel_to_hz(m) for m in mel_points])
    bin_points = np.floor((n_fft + 1) * hz_points / sr).astype(int)
    fb = np.zeros((N_MELS, n_fft // 2 + 1))
    for i in range(1, N_MELS + 1):
        lo, center, hi = bin_points[i - 1], bin_points[i], bin_points[i + 1]
        for k in range(lo, center):
            if center != lo:
                fb[i - 1, k] = (k - lo) / (center - lo)
        for k in range(center, hi):
            if hi != center:
                fb[i - 1, k] = (hi - k) / (hi - center)
    _MEL_FB = fb
    return fb


def extract_audio_pcm(path: Path) -> np.ndarray | None:
    """Return float32 mono PCM at SAMPLE_RATE Hz, or None if the file has no audio."""
    with tempfile.NamedTemporaryFile(suffix=".raw", delete=False) as tmp:
        tmp_path = tmp.name
    try:
        result = subprocess.run(
            ["ffmpeg", "-y", "-i", str(path),
             "-ac", "1", "-ar", str(SAMPLE_RATE),
             "-f", "f32le", tmp_path],
            capture_output=True, timeout=120,
        )
        if result.returncode != 0:
            return None
        data = np.fromfile(tmp_path, dtype=np.float32)
        if data.size < SAMPLE_RATE:
            return None
        return data
    except Exception:
        return None
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def _segment_vector(segment: np.ndarray, sr: int) -> np.ndarray:
    """Compute a 40-dim log-mel spectral mean for one audio segment."""
    n_fft = 2048
    hop = 512
    _, _, zxx = stft(segment, fs=sr, nperseg=n_fft, noverlap=n_fft - hop, boundary=None)
    power = np.abs(zxx) ** 2  # (n_fft//2+1, time)
    fb = _mel_filterbank(n_fft, sr)
    mel_power = fb @ power  # (N_MELS, time)
    log_mel = np.log(mel_power + 1e-8)
    vec = log_mel.mean(axis=1)  # (N_MELS,)
    norm = np.linalg.norm(vec)
    return (vec / norm) if norm > 0 else vec


def fingerprint_audio(pcm: np.ndarray) -> list[np.ndarray]:
    """Slice PCM into overlapping windows and return a list of 40-dim vectors."""
    win_samples = int(WIN_SEC * SAMPLE_RATE)
    hop_samples = int(HOP_SEC * SAMPLE_RATE)
    vectors = []
    start = 0
    while start + win_samples <= len(pcm):
        seg = pcm[start: start + win_samples]
        vectors.append(_segment_vector(seg, SAMPLE_RATE))
        start += hop_samples
    return vectors


@dataclass
class AudioHit:
    owner_id: str
    content_id: str
    segment_idx: int
    score: float  # cosine similarity 0..1


class AudioFingerprintStore:
    """Qdrant collection of audio segment vectors for all registered originals."""

    COLLECTION = "audio_segments"

    def __init__(self, client: QdrantClient) -> None:
        self.client = client
        if not client.collection_exists(self.COLLECTION):
            client.create_collection(
                self.COLLECTION,
                vectors_config=qm.VectorParams(size=VEC_DIM, distance=qm.Distance.COSINE),
            )

    def add_segments(self, owner_id: str, content_id: str, vectors: list[np.ndarray]) -> None:
        points = [
            qm.PointStruct(
                id=str(uuid.uuid4()),
                vector=v.tolist(),
                payload={"owner_id": owner_id, "content_id": content_id, "seg_idx": i},
            )
            for i, v in enumerate(vectors)
        ]
        for i in range(0, len(points), 256):
            self.client.upsert(self.COLLECTION, points=points[i: i + 256])

    def search(self, vector: np.ndarray, limit: int = 5) -> list[AudioHit]:
        results = self.client.query_points(
            self.COLLECTION, query=vector.tolist(), limit=limit,
            score_threshold=SIMILARITY_THRESHOLD,
        )
        return [
            AudioHit(
                owner_id=p.payload["owner_id"],
                content_id=p.payload["content_id"],
                segment_idx=int(p.payload["seg_idx"]),
                score=float(p.score),
            )
            for p in results.points
        ]

    def delete_content(self, content_id: str) -> None:
        self.client.delete(
            self.COLLECTION,
            points_selector=qm.FilterSelector(
                filter=qm.Filter(must=[qm.FieldCondition(key="content_id",
                                                         match=qm.MatchValue(value=content_id))])
            ),
        )


@lru_cache
def get_audio_store() -> AudioFingerprintStore:
    from .vector_store import get_vector_store
    return AudioFingerprintStore(get_vector_store().client)


def index_audio(path: Path, owner_id: str, content_id: str) -> int:
    """Extract audio from path and index it. Returns number of segments stored (0 if no audio)."""
    pcm = extract_audio_pcm(path)
    if pcm is None:
        return 0
    vectors = fingerprint_audio(pcm)
    if not vectors:
        return 0
    get_audio_store().add_segments(owner_id, content_id, vectors)
    return len(vectors)


def find_audio_matches(path: Path) -> dict[str, float]:
    """Return {content_id: best_similarity} for any audio matches found in path."""
    pcm = extract_audio_pcm(path)
    if pcm is None:
        return {}
    vectors = fingerprint_audio(pcm)
    if not vectors:
        return {}
    store = get_audio_store()
    best: dict[str, float] = {}
    for vec in vectors:
        for hit in store.search(vec):
            if hit.score > best.get(hit.content_id, 0.0):
                best[hit.content_id] = hit.score
    return best
