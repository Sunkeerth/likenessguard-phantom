"""
ML models management API.

GET  /api/v1/models        — list all registered HF models and their status
POST /api/v1/models/{name} — trigger background download of a model (admin only)
GET  /api/v1/models/status — quick health summary (deepfake, clip, trustmark)
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from ..models import Role
from ..security import require_role
from ..services.model_manager import ModelStatus, download_model, list_models
from ..services.deepfake_hf import get_hf_deepfake_detector
from ..services.clip_similarity import get_clip_matcher
from ..services.trustmark_wm import is_available as trustmark_available

router = APIRouter(prefix="/api/v1/models", tags=["models"])


class ModelListOut(BaseModel):
    name: str
    model_id: str
    description: str
    size_mb: int
    cached: bool
    downloading: bool
    error: str | None = None
    cache_path: str | None = None

    class Config:
        from_attributes = True


class ServiceStatus(BaseModel):
    deepfake_hf: bool
    deepfake_model: str | None
    clip: bool
    trustmark: bool


@router.get("", response_model=list[ModelListOut])
def list_ml_models(_: Role = Depends(require_role(Role.ADMIN))) -> list[ModelStatus]:
    """List all registered HuggingFace models and their local cache status."""
    return list_models()


@router.get("/status", response_model=ServiceStatus)
def service_status() -> dict:
    """Quick summary of which AI services are live (no auth required — ops use)."""
    hf = get_hf_deepfake_detector()
    clip = get_clip_matcher()
    return {
        "deepfake_hf": hf.available,
        "deepfake_model": hf._model_id if hf.available else None,
        "clip": clip.available,
        "trustmark": trustmark_available(),
    }


@router.post("/{name}")
def download_ml_model(name: str, _: Role = Depends(require_role(Role.ADMIN))) -> dict:
    """Trigger a background download of the named model from HuggingFace Hub."""
    try:
        msg = download_model(name, background=True)
        return {"message": msg}
    except ValueError as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(e))
