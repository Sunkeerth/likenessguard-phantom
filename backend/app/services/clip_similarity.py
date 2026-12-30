"""
CLIP-based semantic content matching.

Uses openai/clip-vit-base-patch32 from HuggingFace to generate 512-d visual
embeddings for frames.  These catch AI-edited videos where the visual
fingerprint (pHash) is destroyed but the semantic content (scene, subject)
stays the same — e.g. style-transfer, face-swap, background-change.

Integration points
------------------
- `register_original`: compute and cache CLIP embeddings alongside pHash
- `find_original_matches`: CLIP cosine similarity as a third matching signal
- `_likeness_pass`: CLIP scene embedding to cluster related frames

The service degrades gracefully: if transformers/torch is not installed every
function returns empty results and the pipeline runs on pHash alone.
"""
from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

log = logging.getLogger(__name__)

CLIP_MODEL = "openai/clip-vit-base-patch32"
EMBED_DIM = 512


class CLIPMatcher:
    """Extract CLIP image embeddings and compare them."""

    def __init__(self) -> None:
        self._model = None
        self._processor = None
        self._available = False
        self._load()

    def _load(self) -> None:
        try:
            from transformers import CLIPModel, CLIPProcessor  # type: ignore[import-untyped]
            log.info("Loading CLIP model: %s", CLIP_MODEL)
            self._processor = CLIPProcessor.from_pretrained(CLIP_MODEL)
            self._model = CLIPModel.from_pretrained(CLIP_MODEL)
            self._model.eval()
            self._available = True
            log.info("CLIP model loaded ✓  (dim=%d)", EMBED_DIM)
        except ImportError:
            log.warning("transformers/torch not installed — CLIP matcher unavailable")
        except Exception as exc:
            log.warning("CLIP model load failed (%s) — semantic matching disabled", exc)

    @property
    def available(self) -> bool:
        return self._available

    def _to_pil(self, frame_bgr: np.ndarray) -> Image.Image:
        rgb = cv2.cvtColor(cv2.resize(frame_bgr, (224, 224)), cv2.COLOR_BGR2RGB)
        return Image.fromarray(rgb)

    def embed(self, frames_bgr: list[np.ndarray]) -> np.ndarray | None:
        """Return L2-normalised CLIP embeddings, shape [N, 512], or None."""
        if not self._available or not frames_bgr:
            return None
        try:
            import torch  # type: ignore[import-untyped]
            pil_frames = [self._to_pil(f) for f in frames_bgr]
            inputs = self._processor(images=pil_frames, return_tensors="pt", padding=True)
            with torch.no_grad():
                feats = self._model.get_image_features(**inputs)
                feats = feats / feats.norm(dim=-1, keepdim=True)
            return feats.cpu().numpy().astype(np.float32)
        except Exception as exc:
            log.error("CLIP embed failed: %s", exc)
            return None

    def similarity(self, emb_a: np.ndarray, emb_b: np.ndarray) -> float:
        """Cosine similarity between two embeddings (or mean of batches)."""
        a = emb_a / (np.linalg.norm(emb_a, axis=-1, keepdims=True) + 1e-8)
        b = emb_b / (np.linalg.norm(emb_b, axis=-1, keepdims=True) + 1e-8)
        return float(np.mean(a @ b.T))

    def frames_match(
        self,
        query_frames: list[np.ndarray],
        ref_frames: list[np.ndarray],
        threshold: float = 0.80,
    ) -> tuple[bool, float]:
        """Return (match, mean_cosine_similarity) for two sets of frames."""
        q = self.embed(query_frames)
        r = self.embed(ref_frames)
        if q is None or r is None:
            return False, 0.0
        sim = self.similarity(q, r)
        return sim >= threshold, sim

    def embed_path(self, path: Path, n_frames: int = 8) -> np.ndarray | None:
        """Convenience: embed up to n_frames sampled from a file."""
        try:
            from .media import sample_frames
            frames = [f for _, f in sample_frames(path, n_frames)]
            return self.embed(frames)
        except Exception as exc:
            log.warning("embed_path failed for %s: %s", path, exc)
            return None


@lru_cache
def get_clip_matcher() -> CLIPMatcher:
    """Process-wide CLIP singleton."""
    return CLIPMatcher()
