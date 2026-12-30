"""
Face detection + embedding.

Production engine: InsightFace `buffalo_l` (RetinaFace detector + ArcFace
recognition, 512-d L2-normalised embeddings). Cosine similarity between two
embeddings ≈ "same person" confidence; ~0.45+ is a strong match.

MockFaceEngine exists only so the test-suite can run without downloading
models — never use it in production.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

import numpy as np

from ..config import settings

EMBEDDING_DIM = 512


@dataclass
class DetectedFace:
    """One face found in an image."""

    bbox: tuple[int, int, int, int]  # x1, y1, x2, y2 in pixels
    det_score: float  # detector confidence 0..1
    embedding: np.ndarray  # shape (512,), L2-normalised float32

    @property
    def size_px(self) -> int:
        """Shorter side of the bounding box — used to reject tiny faces."""
        x1, y1, x2, y2 = self.bbox
        return int(min(x2 - x1, y2 - y1))


class FaceEngine(Protocol):
    """Interface every face engine implements."""

    def detect(self, image_bgr: np.ndarray) -> list[DetectedFace]:
        """Detect all faces in a BGR image and return them with embeddings."""
        ...


class InsightFaceEngine:
    """Real engine backed by InsightFace (CPU or CUDA via onnxruntime)."""

    def __init__(self, model_name: str, use_gpu: bool) -> None:
        """Load models once. First run downloads ~300 MB to ~/.insightface."""
        from insightface.app import FaceAnalysis  # heavy import, keep lazy

        providers = ["CUDAExecutionProvider", "CPUExecutionProvider"] if use_gpu else ["CPUExecutionProvider"]
        self._app = FaceAnalysis(name=model_name, providers=providers, allowed_modules=["detection", "recognition"])
        self._app.prepare(ctx_id=0 if use_gpu else -1, det_size=(640, 640))

    def detect(self, image_bgr: np.ndarray) -> list[DetectedFace]:
        """Run detection + ArcFace embedding on one image."""
        faces = self._app.get(image_bgr)
        out: list[DetectedFace] = []
        for f in faces:
            x1, y1, x2, y2 = (int(v) for v in f.bbox)
            out.append(DetectedFace((x1, y1, x2, y2), float(f.det_score), f.normed_embedding.astype(np.float32)))
        return out


class MockFaceEngine:
    """TEST-ONLY engine: one 'face' = whole image; embedding derived from pixel content.

    Identical images → identical embeddings, different images → ~orthogonal ones,
    which is enough to exercise the full pipeline end-to-end in CI.
    """

    def detect(self, image_bgr: np.ndarray) -> list[DetectedFace]:
        """Return a single deterministic pseudo-face covering the image."""
        h, w = image_bgr.shape[:2]
        small = image_bgr[:: max(1, h // 32), :: max(1, w // 32)].tobytes()
        seed = int.from_bytes(hashlib.sha256(small).digest()[:8], "big")
        vec = np.random.default_rng(seed).standard_normal(EMBEDDING_DIM).astype(np.float32)
        vec /= np.linalg.norm(vec)
        return [DetectedFace((0, 0, w, h), 0.99, vec)]


@lru_cache
def get_face_engine() -> FaceEngine:
    """Return the configured engine (loaded once per process)."""
    if settings.face_engine == "mock":
        if settings.is_production:
            raise RuntimeError("Mock face engine is not allowed in production")
        return MockFaceEngine()
    return InsightFaceEngine(settings.insightface_model, settings.use_gpu)
