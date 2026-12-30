"""
DWT-DCT-SVD invisible watermark (embed / extract bits).

Adapted from invisible-watermark 0.2.0 (imwatermark/dwtDctSvd.py)
https://github.com/ShieldMnt/invisible-watermark — MIT License, Copyright (c) 2021 ShieldMnt.

Vendored because the package's __init__ imports PyTorch (for a different
algorithm we don't use), which would force a multi-GB dependency on every
install. Behaviour is identical to the original for the parameters we use.

Algorithm: convert to YUV → 1-level Haar DWT of each enabled channel → split the
low-frequency band into 4×4 blocks → DCT each block → quantise its largest
singular value so that (s0 mod scale) encodes one bit → inverse transforms.
Bits are repeated across all blocks, and decoding averages the votes.
"""
from __future__ import annotations

import cv2
import numpy as np
import pywt

BLOCK = 4


def _blocks(frame: np.ndarray):
    """Yield (row_slice, col_slice) for every BLOCK×BLOCK tile, row-major."""
    rows, cols = frame.shape
    for i in range(rows // BLOCK):
        for j in range(cols // BLOCK):
            yield slice(i * BLOCK, i * BLOCK + BLOCK), slice(j * BLOCK, j * BLOCK + BLOCK)


def embed(bgr: np.ndarray, bits: list[int], scales: list[int]) -> np.ndarray:
    """Return a BGR image with `bits` embedded. scales[c] > 0 enables channel c (Y=0, U=1)."""
    rows, cols = bgr.shape[:2]
    r4, c4 = rows // 4 * 4, cols // 4 * 4
    yuv = cv2.cvtColor(bgr, cv2.COLOR_BGR2YUV)
    n = len(bits)
    for ch in range(2):  # Y and U, as in the original implementation
        scale = scales[ch] if ch < len(scales) else 0
        if scale <= 0:
            continue
        ca, (h, v, d) = pywt.dwt2(yuv[:r4, :c4, ch], "haar")
        for k, (rs, cs) in enumerate(_blocks(ca)):
            u, s, vt = np.linalg.svd(cv2.dct(ca[rs, cs]))
            s[0] = (s[0] // scale + 0.25 + 0.5 * bits[k % n]) * scale
            ca[rs, cs] = cv2.idct(u @ np.diag(s) @ vt)
        yuv[:r4, :c4, ch] = pywt.idwt2((ca, (v, h, d)), "haar")
    return cv2.cvtColor(yuv, cv2.COLOR_YUV2BGR)


def extract(bgr: np.ndarray, n_bits: int, scales: list[int]) -> np.ndarray:
    """Read `n_bits` bits (majority vote over all blocks). Returns an int array of 0/1."""
    rows, cols = bgr.shape[:2]
    r4, c4 = rows // 4 * 4, cols // 4 * 4
    yuv = cv2.cvtColor(bgr, cv2.COLOR_BGR2YUV)
    votes: list[list[int]] = [[] for _ in range(n_bits)]
    for ch in range(2):
        scale = scales[ch] if ch < len(scales) else 0
        if scale <= 0:
            continue
        ca, _ = pywt.dwt2(yuv[:r4, :c4, ch], "haar")
        for k, (rs, cs) in enumerate(_blocks(ca)):
            s = np.linalg.svd(cv2.dct(ca[rs, cs]), compute_uv=False)
            votes[k % n_bits].append(int((s[0] % scale) > scale * 0.5))
    avg = np.array([np.mean(v) if v else 0.0 for v in votes])
    return (avg * 255 > 127).astype(int)
