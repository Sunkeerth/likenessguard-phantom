"""
HuggingFace-backed deepfake / AI-face detection.

Auto-downloads a pretrained classifier from the Hub on first use and caches it
locally.  Falls back to the ONNX-only detector in deepfake.py when the HF
dependencies are not installed.

Supported HF models (image-classification pipeline, LABEL_FAKE → prob of fake):
  dima806/deepfake_vs_real_image_detection  — EfficientNet-B4, MIT, FF++/DFDC
  prithivMLmods/Deep-Fake-Detector-v2-Model — ViT-B, Apache-2, multi-dataset

The model is chosen via the HF_DEEPFAKE_MODEL env/config key; the first one is
the default.  Both output a `Fake` label whose score is the probability.
"""
from __future__ import annotations

import logging
import os
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

import cv2
import numpy as np
from PIL import Image

if TYPE_CHECKING:
    from transformers import Pipeline  # type: ignore[import-untyped]

log = logging.getLogger(__name__)

DEFAULT_MODEL = "HoopitAI/video-deepfake-detection-GenD_CLIP_L_14_FF"
FALLBACK_MODEL = "dima806/deepfake_vs_real_image_detection"

# Models that use a simple transformers pipeline (image-classification)
_PIPELINE_MODELS = {
    "dima806/deepfake_vs_real_image_detection",
    "prithivMLmods/Deep-Fake-Detector-v2-Model",
}
# Models that use AutoModel with trust_remote_code (custom inference)
_AUTOMODEL_MODELS = {
    "HoopitAI/video-deepfake-detection-GenD_CLIP_L_14_FF",
}
# Maps each supported model's fake label to 1.0 (for pipeline models)
_FAKE_LABELS: dict[str, set[str]] = {
    "dima806/deepfake_vs_real_image_detection": {"Fake", "FAKE", "fake"},
    "prithivMLmods/Deep-Fake-Detector-v2-Model": {"Fake", "FAKE"},
}
_HF_CACHE_DIR = Path(os.getenv("HF_HOME", Path.home() / ".cache" / "likenessguard_models"))


class HFDeepfakeDetector:
    """Score face crops using a HuggingFace image-classification model."""

    def __init__(self, model_id: str = DEFAULT_MODEL) -> None:
        self._model_id = model_id
        self._pipe: Pipeline | None = None
        self._fake_labels = _FAKE_LABELS.get(model_id, {"Fake", "FAKE", "fake"})
        self._available = False
        self._load()

    def _load(self) -> None:
        try:
            if self._model_id in _AUTOMODEL_MODELS:
                self._load_automodel()
            else:
                self._load_pipeline()
        except ImportError:
            log.warning("transformers not installed — HF deepfake detector unavailable; "
                        "pip install transformers torch to enable it")
        except Exception as exc:
            log.warning("HF deepfake model load failed (%s) — falling back to ONNX detector", exc)
            if self._model_id != FALLBACK_MODEL:
                log.info("Retrying with fallback model %s", FALLBACK_MODEL)
                self._model_id = FALLBACK_MODEL
                self._load_pipeline()

    def _load_automodel(self) -> None:
        """Load HoopitAI-style models with trust_remote_code."""
        from transformers import AutoModel  # type: ignore[import-untyped]
        log.info("Loading HF deepfake model (AutoModel): %s", self._model_id)
        self._pipe = AutoModel.from_pretrained(
            self._model_id, trust_remote_code=True, cache_dir=str(_HF_CACHE_DIR)
        )
        self._pipe.eval()
        self._available = True
        log.info("HF deepfake model loaded ✓  (AutoModel)")

    def _load_pipeline(self) -> None:
        """Load simple image-classification pipeline models."""
        from transformers import pipeline  # type: ignore[import-untyped]
        log.info("Loading HF deepfake model (pipeline): %s", self._model_id)
        self._pipe = pipeline(
            "image-classification",
            model=self._model_id,
            cache_dir=str(_HF_CACHE_DIR),
            device=-1,
        )
        self._available = True
        log.info("HF deepfake model loaded ✓  (pipeline)")

    @property
    def available(self) -> bool:
        return self._available

    @staticmethod
    def _bgr_to_pil(crop_bgr: np.ndarray) -> Image.Image:
        rgb = cv2.cvtColor(cv2.resize(crop_bgr, (224, 224)), cv2.COLOR_BGR2RGB)
        return Image.fromarray(rgb)

    def score(self, crops_bgr: list[np.ndarray]) -> float | None:
        """Mean probability [0..1] that the crops are synthetic.

        Returns None when no model is loaded (human reviewer decides).
        """
        if not self._available or not self._pipe or not crops_bgr:
            return None
        try:
            if self._model_id in _AUTOMODEL_MODELS:
                return self._score_automodel(crops_bgr)
            return self._score_pipeline(crops_bgr)
        except Exception as exc:
            log.error("HF deepfake scoring failed: %s", exc)
            return None

    def _score_automodel(self, crops_bgr: list[np.ndarray]) -> float | None:
        """Score using HoopitAI CLIP-ViT-L/14 model (index 1 = Fake)."""
        try:
            import torch  # type: ignore[import-untyped]
            fake_probs = []
            for crop in crops_bgr:
                pil = self._bgr_to_pil(crop)
                tensor = self._pipe.feature_extractor.preprocess(pil).unsqueeze(0)
                with torch.no_grad():
                    probs = self._pipe(tensor).softmax(dim=-1)
                    fake_probs.append(probs[0, 1].item())  # index 1 = Fake
            return float(np.mean(fake_probs))
        except Exception as exc:
            log.error("AutoModel scoring failed: %s — trying pipeline fallback", exc)
            return None

    def _score_pipeline(self, crops_bgr: list[np.ndarray]) -> float | None:
        """Score using transformers image-classification pipeline."""
        pil_crops = [self._bgr_to_pil(c) for c in crops_bgr]
        results = self._pipe(pil_crops, top_k=None)
        if isinstance(results, dict):
            results = [results]
        fake_probs: list[float] = []
        for preds in results:
            if isinstance(preds, dict):
                preds = [preds]
            fake_p = next(
                (p["score"] for p in preds if p.get("label") in self._fake_labels),
                None,
            )
            if fake_p is None:
                fake_p = 1.0 - max((p["score"] for p in preds), default=0.5)
            fake_probs.append(fake_p)
        return float(np.mean(fake_probs)) if fake_probs else None


@lru_cache
def get_hf_deepfake_detector() -> HFDeepfakeDetector:
    """Process-wide HF detector singleton (lazy, cached)."""
    from ..config import settings
    model_id = getattr(settings, "hf_deepfake_model", DEFAULT_MODEL)
    return HFDeepfakeDetector(model_id)
