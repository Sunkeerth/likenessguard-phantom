"""
TrustMark neural watermarking (Adobe Research, Apache-2.0).

Drop-in upgrade for the DWT-DCT-SVD watermark.  TrustMark uses a neural
encoder/decoder trained on robustness against JPEG, resize, brightness, and
AI-regeneration attacks — giving much higher bit-accuracy than signal-processing
approaches while remaining visually invisible (PSNR > 42 dB on COCO).

GitHub : https://github.com/adobe/trustmark
Paper  : "TrustMark: Universal Watermarking for Arbitrary Resolution Images"
         Bui et al., AAAI 2024

Install
-------
    pip install trustmark

If TrustMark is not installed, all functions fall through to the existing
DWT-DCT-SVD watermark (watermark.py) transparently.

API contract (same signatures as watermark.py)
-----------------------------------------------
    embed_frame(img_bgr, mark_id) → img_bgr        # mark a single frame
    read_bits(img_bgr)             → np.ndarray     # raw 48 bits
    is_available()                 → bool
"""
from __future__ import annotations

import logging

import cv2
import numpy as np
from PIL import Image

log = logging.getLogger(__name__)

_BITS = 48  # same payload width as the existing watermark


def is_available() -> bool:
    """True if the trustmark package is installed."""
    try:
        import trustmark  # noqa: F401
        return True
    except ImportError:
        return False


def _bgr_to_pil(img_bgr: np.ndarray) -> Image.Image:
    return Image.fromarray(cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB))


def _pil_to_bgr(pil: Image.Image) -> np.ndarray:
    return cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)


def embed_frame(img_bgr: np.ndarray, mark_id: int, bits: list[int] | None = None) -> np.ndarray:
    """Embed `bits` (default: encode_payload(mark_id)) into the image.

    Falls back to DWT-DCT-SVD if TrustMark is not installed.
    """
    if not is_available():
        from .watermark import embed_frame as _dwt_embed
        return _dwt_embed(img_bgr, mark_id)

    if bits is None:
        from .watermark import encode_payload
        bits = encode_payload(mark_id)

    try:
        from trustmark import TrustMark  # type: ignore[import-untyped]

        tm = _get_trustmark()
        payload = bytes(int("".join(str(b) for b in bits[:_BITS]), 2).to_bytes(_BITS // 8, "big"))
        pil = _bgr_to_pil(img_bgr)
        watermarked_pil, _, _ = tm.encode(pil, payload)
        return _pil_to_bgr(watermarked_pil)
    except Exception as exc:
        log.warning("TrustMark embed failed (%s) — using DWT-DCT-SVD fallback", exc)
        from .watermark import embed_frame as _dwt_embed
        return _dwt_embed(img_bgr, mark_id)


def read_bits(img_bgr: np.ndarray) -> np.ndarray:
    """Extract raw 48 bits from an image.

    Falls back to DWT-DCT-SVD if TrustMark is not installed.
    """
    if not is_available():
        from .watermark import read_bits as _dwt_read
        return _dwt_read(img_bgr)

    try:
        tm = _get_trustmark()
        pil = _bgr_to_pil(img_bgr)
        payload_bytes, present, bperr = tm.decode(pil)
        if not present:
            return np.zeros(_BITS, dtype=int)
        v = int.from_bytes(payload_bytes[: _BITS // 8], "big")
        return np.array([(v >> (_BITS - 1 - i)) & 1 for i in range(_BITS)], dtype=int)
    except Exception as exc:
        log.warning("TrustMark decode failed (%s) — using DWT-DCT-SVD fallback", exc)
        from .watermark import read_bits as _dwt_read
        return _dwt_read(img_bgr)


# ---- Internal singleton -------------------------------------------------------

_tm_instance = None
_tm_lock = None


def _get_trustmark():
    """Return the process-wide TrustMark instance (lazy init, thread-safe)."""
    global _tm_instance, _tm_lock
    import threading

    if _tm_lock is None:
        _tm_lock = threading.Lock()
    with _tm_lock:
        if _tm_instance is None:
            from trustmark import TrustMark  # type: ignore[import-untyped]
            _tm_instance = TrustMark(use_ECC=False, verbose=False)
            log.info("TrustMark loaded ✓")
    return _tm_instance
