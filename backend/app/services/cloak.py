"""
Anti-AI "cloak" for photos (optional) — makes AI image editors fail on the photo.

Idea (PhotoGuard "encoder attack", Salman et al., 2023): most diffusion
image editors (Stable Diffusion img2img / inpainting and their derivatives)
first pass the photo through an image ENCODER. We add a tiny, nearly
invisible perturbation δ (|δ| ≤ eps per pixel) chosen so the encoder "sees"
a flat grey image instead of the real photo. Edits built on that encoding
come out distorted or unrelated to the person/scene.

    minimise  || E(x + δ) − E(grey) ||²   subject to  ||δ||∞ ≤ eps
    solved with projected gradient descent (PGD), `cloak_steps` iterations

Honest limits — tell users this:
  * It protects against encoders similar to the one it was optimised for
    (default: Stable Diffusion's VAE). Closed models (GPT-image, Gemini,
    Midjourney) use other encoders and may be unaffected.
  * Heavy JPEG compression, resizing, blur or "purification" (denoising /
    re-generating the image) can remove the effect.
  * It does nothing for video yet (per-frame cloaking is too slow today).
  So treat it as an extra hurdle, not a guarantee. The watermark +
  fingerprint + publish gate are the layers that enforce consent.

Requirements: `pip install -r requirements-cloak.txt` (torch, diffusers),
a GPU is strongly recommended, and CLOAK_ENABLED=true. The model is
downloaded from Hugging Face on first use.
"""
from __future__ import annotations

import uuid
from functools import lru_cache
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

from ..config import settings
from .media import storage_path

MAX_SIDE = 1024  # cloak at most this resolution; larger photos are processed tile-free at this size


class CloakUnavailable(RuntimeError):
    """Cloak is disabled or its dependencies are missing."""


@lru_cache
def _load_encoder():
    """Load the target image encoder (Stable Diffusion VAE by default). Returns (encode_fn, device)."""
    if not settings.cloak_enabled:
        raise CloakUnavailable("Anti-AI cloak is not enabled on this server (CLOAK_ENABLED=false)")
    try:
        import torch
        from diffusers import AutoencoderKL
    except ImportError as e:
        raise CloakUnavailable("Cloak needs torch and diffusers: pip install -r requirements-cloak.txt") from e
    device = "cuda" if torch.cuda.is_available() else "cpu"
    vae = AutoencoderKL.from_pretrained(settings.cloak_model).to(device).eval()
    for p in vae.parameters():
        p.requires_grad_(False)

    def encode(x):  # x: [1,3,H,W] in [-1, 1]
        return vae.encode(x).latent_dist.mean

    return encode, device


def cloak_tensor(x, encode: Callable, eps: float, steps: int, step_size: float | None = None):
    """PGD encoder attack on a [1,3,H,W] tensor in [0,1]. Returns the cloaked tensor (same range).

    Separated from model loading so it can be unit-tested with any encoder.
    """
    import torch

    step_size = step_size or eps / 10
    with torch.no_grad():
        target = encode(torch.full_like(x, 0.5) * 2 - 1)  # what the encoder sees for flat grey
    delta = torch.zeros_like(x, requires_grad=True)
    for _ in range(steps):
        loss = torch.nn.functional.mse_loss(encode((x + delta) * 2 - 1), target)
        (grad,) = torch.autograd.grad(loss, delta)
        with torch.no_grad():
            delta -= step_size * grad.sign()  # move the encoding towards "grey"
            delta.clamp_(-eps, eps)  # stay (nearly) invisible
            delta.copy_((x + delta).clamp(0, 1) - x)  # keep valid pixels
    return (x + delta).detach()


def cloak_image(img_bgr: np.ndarray, encode: Callable | None = None, device: str = "cpu") -> np.ndarray:
    """Return a cloaked copy of a BGR photo."""
    import torch

    if encode is None:
        encode, device = _load_encoder()
    h, w = img_bgr.shape[:2]
    scale = min(1.0, MAX_SIDE / max(h, w))
    # encoder needs sides divisible by 8
    tw, th = max(8, int(w * scale) // 8 * 8), max(8, int(h * scale) // 8 * 8)
    small = cv2.resize(img_bgr, (tw, th), interpolation=cv2.INTER_AREA)
    x = torch.from_numpy(cv2.cvtColor(small, cv2.COLOR_BGR2RGB)).permute(2, 0, 1)[None].float().div(255).to(device)
    xc = cloak_tensor(x, encode, settings.cloak_eps, settings.cloak_steps)
    delta = (xc - x)[0].permute(1, 2, 0).cpu().numpy()[:, :, ::-1]  # RGB→BGR
    up = cv2.resize(delta, (w, h), interpolation=cv2.INTER_LINEAR) * 255.0
    return np.clip(img_bgr.astype(np.float32) + up, 0, 255).astype(np.uint8)


def cloak_file(path: Path) -> Path:
    """Cloak a photo file; returns a new lossless PNG (so JPEG doesn't erase the cloak before watermarking)."""
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        raise CloakUnavailable("Could not read image for cloaking")
    out = storage_path("tmp", f"{uuid.uuid4()}.png")
    cv2.imwrite(str(out), cloak_image(img))
    return out
