"""
Media handling: safe downloads, image decoding and video frame sampling.

Only official/legal sources are fetched: direct media URLs the user supplies,
files the user uploads, and thumbnails from the YouTube Data API. We do NOT
scrape or rip videos from Instagram/YouTube (that breaks their Terms).
"""
from __future__ import annotations

import ipaddress
import socket
import uuid
from pathlib import Path
from urllib.parse import urlparse

import cv2
import httpx
import numpy as np

from ..config import settings

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
_CT_EXT = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "video/mp4": ".mp4",
           "video/quicktime": ".mov", "video/webm": ".webm"}


class MediaError(ValueError):
    """Raised for unsupported, unsafe, or unreadable media."""


def storage_path(*parts: str) -> Path:
    """Return a path inside STORAGE_DIR, creating parent folders."""
    p = Path(settings.storage_dir, *parts)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _assert_public_host(url: str) -> None:
    """Block SSRF: refuse URLs resolving to private, loopback or link-local addresses."""
    host = urlparse(url).hostname
    if not host:
        raise MediaError("URL has no host")
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as e:
        raise MediaError(f"Cannot resolve host {host}") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise MediaError("URL points to a non-public address")


def download(url: str) -> Path:
    """Download a media file (size-capped, type-checked) into storage/downloads/."""
    _assert_public_host(url)
    limit = settings.max_upload_mb * 1024 * 1024
    with httpx.stream("GET", url, follow_redirects=True, timeout=30.0) as r:
        r.raise_for_status()
        ctype = r.headers.get("content-type", "").split(";")[0].strip()
        ext = _CT_EXT.get(ctype) or Path(urlparse(url).path).suffix.lower()
        if ext not in IMAGE_EXT | VIDEO_EXT:
            raise MediaError(f"Unsupported media type: {ctype or ext}")
        dest = storage_path("downloads", f"{uuid.uuid4()}{ext}")
        size = 0
        with open(dest, "wb") as f:
            for chunk in r.iter_bytes():
                size += len(chunk)
                if size > limit:
                    f.close()
                    dest.unlink(missing_ok=True)
                    raise MediaError(f"File larger than {settings.max_upload_mb} MB")
                f.write(chunk)
    return dest


def decode_image_bytes(data: bytes) -> np.ndarray:
    """Decode image bytes (jpg/png/webp) into a BGR numpy array."""
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise MediaError("Could not decode image")
    return img


def probe(path: Path) -> tuple[str, float]:
    """Return (media_type, duration_seconds). Images have duration 0."""
    ext = path.suffix.lower()
    if ext in IMAGE_EXT:
        return "image", 0.0
    if ext not in VIDEO_EXT:
        raise MediaError(f"Unsupported file type {ext}")
    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise MediaError("Could not open video")
        total = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        return "video", float(total / fps)
    finally:
        cap.release()


def file_sha256(path: Path) -> str:
    """SHA-256 of a file, streamed (works for large videos)."""
    import hashlib

    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sample_frames(path: Path, n: int) -> list[tuple[float, np.ndarray]]:
    """Return up to `n` (timestamp_seconds, BGR frame) pairs spread evenly across the media.

    Images return a single frame at t=0.
    """
    ext = path.suffix.lower()
    if ext in IMAGE_EXT:
        return [(0.0, decode_image_bytes(path.read_bytes()))]
    if ext not in VIDEO_EXT:
        raise MediaError(f"Unsupported file type {ext}")

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise MediaError("Could not open video")
    try:
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        if total <= 0:
            raise MediaError("Video has no readable frames")
        idxs = np.linspace(0, total - 1, num=min(n, total), dtype=int)
        frames = []
        for i in idxs:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
            ok, frame = cap.read()
            if ok:
                frames.append((float(i / fps), frame))
        if not frames:
            raise MediaError("Could not read any frames")
        return frames
    finally:
        cap.release()
