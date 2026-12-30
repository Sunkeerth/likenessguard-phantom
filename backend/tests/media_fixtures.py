"""Synthetic 'real-looking' media for tests: textured scenes, an AI-style edit, and short videos."""
from pathlib import Path

import cv2
import numpy as np


def scene(seed: int, w: int = 960, h: int = 540, shift: int = 0) -> np.ndarray:
    """A textured scene (gradient sky, ground, shapes, text) — something ORB and pHash can latch onto."""
    rng = np.random.default_rng(seed)
    img = np.zeros((h, w, 3), np.uint8)
    top, bottom = rng.integers(40, 220, 3), rng.integers(40, 220, 3)
    for y in range(h):
        img[y, :] = (top + (bottom - top) * y / h).astype(np.uint8)
    horizon = int(h * rng.uniform(0.5, 0.8))
    cv2.rectangle(img, (0, horizon), (w, h), tuple(int(v) for v in rng.integers(20, 160, 3)), -1)
    for _ in range(25):
        c = tuple(int(v) for v in rng.integers(0, 255, 3))
        x, y = int(rng.integers(0, w)) + shift, int(rng.integers(0, h))
        if rng.random() < 0.5:
            cv2.circle(img, (x, y), int(rng.integers(10, 60)), c, -1)
        else:
            cv2.rectangle(img, (x, y), (x + int(rng.integers(20, 120)), y + int(rng.integers(20, 90))), c, -1)
    tx, ty = int(rng.integers(20, w // 2)), int(rng.integers(60, h - 20))
    words = ["TRAVEL", "VLOG", "DANCE", "COOKING", "MUSIC", "STUDIO", "GAMING", "FITNESS"]
    cv2.putText(img, f"{words[seed % len(words)]} {seed}", (tx + shift, ty), cv2.FONT_HERSHEY_DUPLEX, 1.6,
                (255, 255, 255), 3)
    noise = rng.integers(0, 12, img.shape, dtype=np.uint8)
    return cv2.add(img, noise)


def ai_edit(img: np.ndarray, frac_w: float = 0.25, frac_h: float = 0.3) -> np.ndarray:
    """Simulate an AI edit: paint a new 'object' (textured blob + face-like ellipse) into one region."""
    out = img.copy()
    h, w = out.shape[:2]
    x0, y0 = int(w * 0.55), int(h * 0.25)
    x1, y1 = x0 + int(w * frac_w), y0 + int(h * frac_h)
    rng = np.random.default_rng(99)
    patch = rng.integers(0, 255, (y1 - y0, x1 - x0, 3), dtype=np.uint8)
    out[y0:y1, x0:x1] = cv2.GaussianBlur(patch, (9, 9), 0)
    cv2.ellipse(out, ((x0 + x1) // 2, (y0 + y1) // 2), ((x1 - x0) // 3, (y1 - y0) // 3), 0, 0, 360, (90, 160, 230), -1)
    return out


def repost_transform(img: np.ndarray) -> np.ndarray:
    """What a re-uploader typically does: crop ~4%, resize, recompress."""
    h, w = img.shape[:2]
    cropped = img[int(h * 0.04):int(h * 0.96), int(w * 0.04):int(w * 0.96)]
    small = cv2.resize(cropped, (720, int(720 * cropped.shape[0] / cropped.shape[1])))
    ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 70])
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


def jpg(img: np.ndarray) -> bytes:
    """Encode an image as JPEG bytes."""
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()


def write_video(path: Path, seed: int, seconds: int = 6, fps: int = 10, edit: bool = False,
                transform: bool = False) -> Path:
    """Write a short mp4 of a slowly panning scene, optionally AI-edited and re-uploaded."""
    frames = []
    for i in range(seconds * fps):
        f = scene(seed, shift=i // 3)
        if edit:
            f = ai_edit(f)
        if transform:
            f = repost_transform(f)
        frames.append(f)
    h, w = frames[0].shape[:2]
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for f in frames:
        vw.write(f)
    vw.release()
    return path
