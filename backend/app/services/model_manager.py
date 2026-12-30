"""
Model manager — downloads and caches ML models from HuggingFace Hub.

Provides a unified download/cache interface for ONNX and HuggingFace Transformers
models used by LikenessGuard.  All models land in $HF_HOME/likenessguard_models.

Models managed here
-------------------
deepfake_onnx    — EfficientNet-B4 deepfake detector ONNX export
                   (converted from dima806/deepfake_vs_real_image_detection)

The module also exposes a /api/v1/models status endpoint (via its router) so the
admin dashboard can show which models are present and trigger downloads.
"""
from __future__ import annotations

import hashlib
import logging
import os
import threading
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)

_HF_HOME = Path(os.getenv("HF_HOME", Path.home() / ".cache" / "likenessguard_models"))

# Registry of downloadable models
_REGISTRY: dict[str, dict] = {
    "deepfake_primary": {
        "type": "transformers",
        "model_id": "HoopitAI/video-deepfake-detection-GenD_CLIP_L_14_FF",
        "description": "CLIP-ViT-L/14 video deepfake detector (MIT, FF++, 94.26% video AUROC)",
        "size_mb": 890,
    },
    "deepfake_light": {
        "type": "transformers",
        "model_id": "dima806/deepfake_vs_real_image_detection",
        "description": "EfficientNet-B4 deepfake image classifier (Apache-2.0, FF++/DFDC, 72 MB)",
        "size_mb": 72,
    },
    "clip": {
        "type": "transformers",
        "model_id": "openai/clip-vit-base-patch32",
        "description": "CLIP ViT-B/32 for semantic content matching (MIT license, 350 MB)",
        "size_mb": 350,
    },
}


@dataclass
class ModelStatus:
    name: str
    model_id: str
    description: str
    size_mb: int
    cached: bool = False
    downloading: bool = False
    error: str | None = None
    cache_path: str | None = None


_lock = threading.Lock()
_download_threads: dict[str, threading.Thread] = {}


def list_models() -> list[ModelStatus]:
    """Return status of all registered models."""
    statuses = []
    for name, info in _REGISTRY.items():
        s = ModelStatus(
            name=name,
            model_id=info["model_id"],
            description=info["description"],
            size_mb=info["size_mb"],
        )
        cache_dir = _HF_HOME / _safe_name(info["model_id"])
        s.cached = _is_cached(info["model_id"])
        s.cache_path = str(cache_dir) if s.cached else None
        with _lock:
            s.downloading = name in _download_threads and _download_threads[name].is_alive()
        statuses.append(s)
    return statuses


def _safe_name(model_id: str) -> str:
    return model_id.replace("/", "--")


def _is_cached(model_id: str) -> bool:
    """Check whether the model directory is non-empty in the HF cache."""
    try:
        from huggingface_hub import scan_cache_dir  # type: ignore[import-untyped]
        info = scan_cache_dir()
        for repo in info.repos:
            if repo.repo_id == model_id:
                return True
        return False
    except ImportError:
        # Fallback: check the local cache directory manually
        cache_dir = Path(_HF_HOME) / "hub" / f"models--{_safe_name(model_id)}"
        return cache_dir.exists() and any(cache_dir.iterdir())
    except Exception:
        return False


def download_model(name: str, background: bool = True) -> str:
    """Trigger download of a registered model.

    Returns immediately when background=True (spawns a thread).
    Returns the cache path when background=False (blocks).
    """
    info = _REGISTRY.get(name)
    if not info:
        raise ValueError(f"Unknown model: {name}. Available: {list(_REGISTRY)}")

    model_id = info["model_id"]

    with _lock:
        if name in _download_threads and _download_threads[name].is_alive():
            return f"Download already in progress for {name}"

    def _do_download():
        log.info("Downloading %s from HuggingFace Hub…", model_id)
        try:
            if info["type"] == "transformers":
                from transformers import AutoModel, AutoProcessor  # type: ignore[import-untyped]
                AutoProcessor.from_pretrained(model_id, cache_dir=str(_HF_HOME))
                AutoModel.from_pretrained(model_id, cache_dir=str(_HF_HOME))
            log.info("Model %s downloaded ✓", model_id)
        except Exception as exc:
            log.error("Failed to download %s: %s", model_id, exc)

    if background:
        t = threading.Thread(target=_do_download, name=f"dl-{name}", daemon=True)
        with _lock:
            _download_threads[name] = t
        t.start()
        return f"Download started for {name} ({model_id})"
    else:
        _do_download()
        return str(_HF_HOME / _safe_name(model_id))
