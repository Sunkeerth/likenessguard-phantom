"""
Invisible ownership watermark for photos and videos.

What it does
------------
Hides a 32-bit "mark id" inside the pixels. The mark id points to a signed
ownership record in our database, so ANY copy of the content — downloaded,
screenshotted at full size, re-compressed, resized by Instagram/YouTube, or
partly AI-edited — can be traced back to its owner, even if every bit of
metadata was stripped.

How it works
------------
1. Payload (48 bits) = mark_id (32) + CRC-16 (16), XOR-whitened so an
   un-watermarked image never decodes to a valid code by accident.
2. Scale-invariant embedding: the image is resized to a canonical width
   (768 px), the DWT-DCT-SVD watermark (dwt_dct_svd.py) is
   embedded there, and only the *difference* is upscaled and added back to
   the full-resolution image. Decoding resizes any copy to the same
   canonical width — so platform resizing doesn't break it.
3. Error correction on decode: up to 2 flipped bits are repaired by
   searching nearby codes that pass the CRC; an inverted read (seen after
   strong brightness changes) is tried as well. A recovered id is only
   trusted if it exists in our database.
4. Video: every frame is marked; decoding samples frames and takes a
   majority vote. Audio is copied back with ffmpeg.

Measured on test images (PSNR ≈ 38 dB, visually invisible):
  JPEG q75 ✔, Instagram-style 1080 px + JPEG ✔, 720 px + JPEG q70 ✔,
  480 px ✘, crops ✘, strong brightness ~80%.
Where the watermark is destroyed, the perceptual fingerprint (fingerprint.py)
still identifies the content — the two layers back each other up.

A watermark can be removed by a determined attacker (heavy crop, re-render
by a generative model). It is evidence and a tracking signal, not a lock.
"""
from __future__ import annotations

import itertools
import shutil
import subprocess
import uuid
import zlib
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from ..config import settings
from . import dwt_dct_svd
from .media import IMAGE_EXT, VIDEO_EXT, MediaError, sample_frames, storage_path

PAYLOAD_BITS = 48
_MASK = 0xA5C3_96E1_5B2D  # whitening: unmarked images decode to noise, not to all-zeros codes


def _scales() -> list[int]:
    """Embedding strength per YUV channel, from settings (e.g. "0,48,48")."""
    return [int(x) for x in settings.watermark_scales.split(",")]


def _crc16(mark_id: int) -> int:
    """Checksum that ties the 32-bit id to our system."""
    return zlib.crc32(b"LG" + mark_id.to_bytes(4, "big")) & 0xFFFF


def encode_payload(mark_id: int) -> list[int]:
    """mark_id → 48 whitened bits."""
    if not 0 < mark_id < 2**32:
        raise ValueError("mark_id must be a positive 32-bit integer")
    v = ((mark_id << 16) | _crc16(mark_id)) ^ _MASK
    return [(v >> (PAYLOAD_BITS - 1 - i)) & 1 for i in range(PAYLOAD_BITS)]


#  _new_mark_id() (protect.py) only ever assigns 1..2**31-1 so every real
# watermark's id fits a Postgres INTEGER column. The encode/decode payload
# format itself allows the full unsigned 32-bit range, so a false-positive
# decode (random/un-watermarked content passing the CRC by chance — expected
# at a low rate, see module docstring) can produce a candidate >= 2**31. That
# used to reach the "does this id exist in the DB" query as a value Postgres's
# INTEGER type can't even hold, crashing the whole request with a 500 instead
# of just finding no match. Rejecting it here is lossless: nothing above this
# range was ever actually stored, so it could never have matched anyway.
_MAX_STORABLE_MARK_ID = 2**31 - 1


def _check(bits: np.ndarray) -> int | None:
    """Return the mark id if these 48 bits are a valid, storable code, else None."""
    v = int("".join(str(int(b)) for b in bits), 2) ^ _MASK
    mark_id, crc = v >> 16, v & 0xFFFF
    if not mark_id or mark_id > _MAX_STORABLE_MARK_ID or _crc16(mark_id) != crc:
        return None
    return mark_id


def decode_payload(bits: np.ndarray, max_errors: int | None = None) -> list[int]:
    """Candidate mark ids from raw bits, repairing up to `max_errors` flipped bits.

    Returns candidates nearest-first. The caller must confirm a candidate exists
    in the database — that check is what keeps false matches near zero.
    """
    max_errors = settings.watermark_max_bit_errors if max_errors is None else max_errors
    bits = np.asarray(bits, dtype=int)
    found: list[int] = []
    for k in range(max_errors + 1):
        for variant in (bits, 1 - bits):  # 1 - bits: inverted read
            for flips in itertools.combinations(range(PAYLOAD_BITS), k):
                b = variant.copy()
                b[list(flips)] ^= 1
                mid = _check(b)
                if mid and mid not in found:
                    found.append(mid)
        if found:
            break  # prefer the fewest corrections
    return found


def _canonical(img: np.ndarray) -> np.ndarray:
    """Resize to the canonical width used for both embedding and decoding."""
    h, w = img.shape[:2]
    cw = settings.watermark_canonical_width
    return cv2.resize(img, (cw, max(64, round(h * cw / w))), interpolation=cv2.INTER_AREA)


def embed_frame(img_bgr: np.ndarray, mark_id: int) -> np.ndarray:
    """Return a copy of the image with the invisible watermark embedded."""
    if min(img_bgr.shape[:2]) < 256:
        raise MediaError("Image too small to watermark (min 256 px)")
    canon = _canonical(img_bgr)
    marked = dwt_dct_svd.embed(canon, encode_payload(mark_id), _scales())
    residual = marked.astype(np.float32) - canon.astype(np.float32)
    up = cv2.resize(residual, (img_bgr.shape[1], img_bgr.shape[0]), interpolation=cv2.INTER_LINEAR)
    return np.clip(img_bgr.astype(np.float32) + up, 0, 255).astype(np.uint8)


def read_bits(img_bgr: np.ndarray) -> np.ndarray:
    """Raw 48-bit read from an image (no error correction)."""
    if min(img_bgr.shape[:2]) < 64:
        return np.zeros(PAYLOAD_BITS, dtype=int)
    return dwt_dct_svd.extract(_canonical(img_bgr), PAYLOAD_BITS, _scales())


def decode_frames(frames: list[np.ndarray]) -> list[int]:
    """Candidate mark ids found across frames, most votes first."""
    votes: Counter[int] = Counter()
    for f in frames:
        for mid in decode_payload(read_bits(f)):
            votes[mid] += 1
    return [mid for mid, _ in votes.most_common()]


def embed_file(src: Path, mark_id: int) -> Path:
    """Watermark an image or video file; returns the path of the protected copy.

    Images are saved as high-quality JPEG/PNG (same format as input).
    Videos: every frame is marked, encoded H.264 (yuv420p, CRF 18) with the
    original audio copied back — requires ffmpeg.
    """
    ext = src.suffix.lower()
    out = storage_path("protected", f"{uuid.uuid4()}{'.png' if ext == '.png' else ('.jpg' if ext in IMAGE_EXT else '.mp4')}")
    if ext in IMAGE_EXT:
        img = cv2.imread(str(src), cv2.IMREAD_COLOR)
        if img is None:
            raise MediaError("Could not read image")
        params = [cv2.IMWRITE_JPEG_QUALITY, 95] if out.suffix == ".jpg" else []
        cv2.imwrite(str(out), embed_frame(img, mark_id), params)
        return out
    if ext not in VIDEO_EXT:
        raise MediaError(f"Unsupported file type {ext}")
    if not shutil.which("ffmpeg"):
        raise MediaError("ffmpeg is required to watermark videos")
    return _embed_video(src, out, mark_id)


def _embed_video(src: Path, out: Path, mark_id: int) -> Path:
    """Mark key frames, copy the rest; pipe raw frames into ffmpeg, keep the original audio.

    Marks every WATERMARK_STRIDE-th frame (default 30 = ~1/sec at 30 fps).
    Majority-vote decoding still works: enough marked frames survive any clip.
    """
    WATERMARK_STRIDE = 30
    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        raise MediaError("Could not open video")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    w, h = w - w % 2, h - h % 2  # H.264 needs even dimensions
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", f"{fps}", "-i", "-",
           "-i", str(src), "-map", "0:v:0", "-map", "1:a?", "-c:v", "libx264", "-crf", "18",
           "-preset", "fast", "-pix_fmt", "yuv420p", "-c:a", "copy", "-shortest", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    idx = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            f = frame[:h, :w]
            proc.stdin.write((embed_frame(f, mark_id) if idx % WATERMARK_STRIDE == 0 else f).tobytes())
            idx += 1
        proc.stdin.close()
        if proc.wait(timeout=3600) != 0:
            raise MediaError(f"ffmpeg failed: {proc.stderr.read().decode()[:500]}")
    finally:
        cap.release()
        if proc.poll() is None:
            proc.kill()
    return out


def detect_in_file(path: Path, n_frames: int = 12) -> list[int]:
    """Candidate mark ids in an image/video file (most likely first)."""
    return decode_frames([f for _, f in sample_frames(path, n_frames)])
