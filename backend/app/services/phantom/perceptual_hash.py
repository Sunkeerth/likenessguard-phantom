"""
PHANTOM Layer 1 — Perceptual Hash (pHash + dHash fusion)

Unlike ContentDNA which catches exact copies, perceptual hashing catches
*semantically similar* content — cropped, resized, color-shifted, or
lightly AI-edited versions of the original.

Two independent algorithms are fused:
  pHash   — Discrete Cosine Transform (DCT) on a greyscale thumbnail.
             Resistant to: resize, minor color changes, mild JPEG artifacts.
  dHash   — Gradient hash (row differences on a thumbnail).
             Resistant to: crop, brightness shift, saturation change.
  aHash   — Average hash as a third vote.

Fusion: 192-bit concatenation  pHash(64) ‖ dHash(64) ‖ aHash(64)
        → Hamming distance matching instead of exact equality.

Hamming distance ≤ 10 (out of 192) → "perceptually identical" (same video frame).
Hamming distance ≤ 25           → "perceptually similar" (derivative/re-edit).
Hamming distance  > 50           → different content.

Zero external dependencies: uses only struct, hashlib, and minimal PIL
(already a transitive dep via OpenCV/insightface).
"""
from __future__ import annotations

import hashlib
import struct
from pathlib import Path
from typing import NamedTuple


class PerceptualHash(NamedTuple):
    phash: int      # 64-bit DCT hash
    dhash: int      # 64-bit gradient hash
    ahash: int      # 64-bit average hash
    fusion: str     # 192-bit hex string (phash‖dhash‖ahash)

    def hamming_distance(self, other: "PerceptualHash") -> int:
        """Bit-level Hamming distance between two perceptual hashes (0–192)."""
        a = int(self.fusion, 16)
        b = int(other.fusion, 16)
        return bin(a ^ b).count("1")

    def is_similar(self, other: "PerceptualHash", threshold: int = 25) -> bool:
        return self.hamming_distance(other) <= threshold


def _load_grey_pixels(path: Path, size: int) -> list[list[int]]:
    """Load image/video-first-frame as a greyscale (size×size) pixel grid."""
    try:
        from PIL import Image
        img = Image.open(path).convert("L").resize((size, size))
        return [[img.getpixel((x, y)) for x in range(size)] for y in range(size)]
    except Exception:
        # Fallback for video: extract first frame with OpenCV
        try:
            import cv2  # type: ignore[import]
            cap = cv2.VideoCapture(str(path))
            ok, frame = cap.read()
            cap.release()
            if not ok:
                raise ValueError("Cannot decode first frame")
            import numpy as np  # noqa: F401
            grey = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (size, size))
            return [[int(grey[y, x]) for x in range(size)] for y in range(size)]
        except Exception as e:
            raise ValueError(f"Cannot load pixels from {path}: {e}") from e


def _phash(pixels: list[list[int]], size: int = 32) -> int:
    """64-bit DCT perceptual hash."""
    import math
    n = size
    # Compute 2D DCT manually (pure python, only on 32×32)
    dct: list[list[float]] = []
    for u in range(n):
        row = []
        for v in range(n):
            su = math.sqrt(1 / n) if u == 0 else math.sqrt(2 / n)
            sv = math.sqrt(1 / n) if v == 0 else math.sqrt(2 / n)
            total = sum(
                pixels[x][y]
                * math.cos((2 * x + 1) * u * math.pi / (2 * n))
                * math.cos((2 * y + 1) * v * math.pi / (2 * n))
                for x in range(n) for y in range(n)
            )
            row.append(su * sv * total)
        dct.append(row)
    # Take 8×8 top-left of DCT (low frequencies), skip DC component
    low = [dct[u][v] for u in range(1, 9) for v in range(1, 9)]
    median = sorted(low)[len(low) // 2]
    bits = sum((1 << i) for i, v in enumerate(low) if v > median)
    return bits


def _dhash(pixels: list[list[int]], size: int = 9) -> int:
    """64-bit difference hash (horizontal gradient)."""
    bits = 0
    for y in range(8):
        for x in range(8):
            if pixels[y][x] > pixels[y][x + 1]:
                bits |= 1 << (y * 8 + x)
    return bits


def _ahash(pixels: list[list[int]], size: int = 8) -> int:
    """64-bit average hash."""
    flat = [pixels[y][x] for y in range(size) for x in range(size)]
    mean = sum(flat) / len(flat)
    return sum((1 << i) for i, v in enumerate(flat) if v > mean)


def compute_perceptual_hash(path: Path) -> PerceptualHash:
    """
    Compute the 192-bit PHANTOM perceptual hash for a file.

    Works on images directly; for video, hashes the first frame.
    Call this on multiple frames for video temporal similarity.
    """
    px32 = _load_grey_pixels(path, 32)
    px9  = _load_grey_pixels(path, 9)   # 9×9 for dHash (needs +1 col)
    px8  = _load_grey_pixels(path, 8)

    ph = _phash(px32)
    dh = _dhash(px9)
    ah = _ahash(px8)
    fusion = f"{ph:016x}{dh:016x}{ah:016x}"
    return PerceptualHash(phash=ph, dhash=dh, ahash=ah, fusion=fusion)
