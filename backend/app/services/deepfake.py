"""
Synthetic / deepfake face detection (pluggable).

There is no single "correct" public deepfake model, and detectors go stale as
new generators appear — so the model is a swappable ONNX file you train or
choose yourself (e.g. an EfficientNet/Xception fine-tuned on FaceForensics++,
DFDC, or Celeb-DF), set via DEEPFAKE_MODEL_PATH.

ONNX model contract expected by this module:
    input : float32 tensor [N, 3, 224, 224], RGB, ImageNet-normalised
    output: float32 tensor [N, 1] (logit) or [N, 2] (softmax: [real, fake])

If no model is configured, score() returns None and the case is still opened
— the human reviewer decides whether the content is synthetic. We never fake
a score.
"""
from __future__ import annotations

from functools import lru_cache

import cv2
import numpy as np

from ..config import settings

_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


class DeepfakeDetector:
    """Scores face crops for likelihood of being AI-generated/manipulated."""

    def __init__(self, model_path: str | None) -> None:
        """Load the ONNX session if a model path is configured."""
        self._session = None
        if model_path:
            import onnxruntime as ort

            providers = ["CUDAExecutionProvider", "CPUExecutionProvider"] if settings.use_gpu else ["CPUExecutionProvider"]
            self._session = ort.InferenceSession(model_path, providers=providers)
            self._input = self._session.get_inputs()[0].name

    @property
    def available(self) -> bool:
        """True when a real model is loaded."""
        return self._session is not None

    @staticmethod
    def _preprocess(crops_bgr: list[np.ndarray]) -> np.ndarray:
        """Resize to 224, BGR→RGB, ImageNet-normalise, stack to NCHW."""
        batch = []
        for c in crops_bgr:
            img = cv2.cvtColor(cv2.resize(c, (224, 224)), cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
            batch.append(((img - _MEAN) / _STD).transpose(2, 0, 1))
        return np.stack(batch).astype(np.float32)

    def score(self, crops_bgr: list[np.ndarray]) -> float | None:
        """Mean probability (0..1) that the face crops are synthetic, or None without a model."""
        if not self.available or not crops_bgr:
            return None
        out = self._session.run(None, {self._input: self._preprocess(crops_bgr)})[0]
        if out.shape[-1] == 2:  # softmax [real, fake]
            e = np.exp(out - out.max(axis=1, keepdims=True))
            probs = (e / e.sum(axis=1, keepdims=True))[:, 1]
        else:  # single logit
            probs = 1.0 / (1.0 + np.exp(-out.reshape(-1)))
        return float(np.mean(probs))


def crop_face(image_bgr: np.ndarray, bbox: tuple[int, int, int, int], margin: float = 0.25) -> np.ndarray:
    """Crop a face with extra margin (detectors look at blending edges around the face)."""
    h, w = image_bgr.shape[:2]
    x1, y1, x2, y2 = bbox
    mx, my = int((x2 - x1) * margin), int((y2 - y1) * margin)
    return image_bgr[max(0, y1 - my) : min(h, y2 + my), max(0, x1 - mx) : min(w, x2 + mx)]


@lru_cache
def get_deepfake_detector() -> DeepfakeDetector:
    """Process-wide detector instance."""
    return DeepfakeDetector(settings.deepfake_model_path)
