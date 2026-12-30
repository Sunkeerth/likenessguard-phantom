"""
AI-style modification tool for LikenessGuard end-to-end testing.

Usage:
  python ai_modify.py <input_file>  [--preset <name>]

Supported inputs : JPG, PNG, GIF, WebP, MP4, MOV, AVI, MKV, WEBM
Output           : saved next to the input as <name>_ai_modified.<ext>

Presets (default = instagram):
  instagram  — colour-grade + vignette + sharpening  (typical IG filter)
  youtube    — slight letterbox crop + contrast boost + subtle text burn-in
  deepfake   — focal-region hue shift + noise injection + re-encode artefact
  subtle     — minimal change — tests fingerprint sensitivity

The pHash is designed to survive these edits (low-frequency DCT is stable).
"""

import argparse
import sys
import uuid
from pathlib import Path

import cv2
import numpy as np


# ── helpers ──────────────────────────────────────────────────────────────────

def _grade_instagram(frame: np.ndarray) -> np.ndarray:
    """Warm colour grade + gentle vignette + slight sharpen."""
    out = frame.astype(np.float32)
    # Warm tint: lift reds, lower blues
    out[:, :, 2] = np.clip(out[:, :, 2] * 1.12, 0, 255)   # R up
    out[:, :, 0] = np.clip(out[:, :, 0] * 0.90, 0, 255)   # B down
    out[:, :, 1] = np.clip(out[:, :, 1] * 1.03, 0, 255)   # G slight
    # Vignette
    h, w = out.shape[:2]
    Y, X = np.ogrid[:h, :w]
    cx, cy = w / 2, h / 2
    mask = 1 - np.clip(((X - cx) ** 2 + (Y - cy) ** 2) / (0.75 * min(cx, cy)) ** 2, 0, 1) * 0.35
    out = out * mask[:, :, np.newaxis]
    # Sharpen kernel
    kernel = np.array([[0, -0.3, 0], [-0.3, 2.2, -0.3], [0, -0.3, 0]], np.float32)
    out = cv2.filter2D(np.clip(out, 0, 255).astype(np.uint8), -1, kernel).astype(np.float32)
    return np.clip(out, 0, 255).astype(np.uint8)


def _grade_youtube(frame: np.ndarray) -> np.ndarray:
    """Slight contrast boost + subtle letterbox crop (2% each side)."""
    h, w = frame.shape[:2]
    crop = int(h * 0.02)
    cropped = frame[crop:h - crop, :].copy()
    resized = cv2.resize(cropped, (w, h))
    # Contrast / brightness
    out = cv2.convertScaleAbs(resized, alpha=1.08, beta=5)
    # Subtle blue-teal grade (YouTube look)
    out = out.astype(np.float32)
    out[:, :, 0] = np.clip(out[:, :, 0] * 1.05, 0, 255)
    out[:, :, 1] = np.clip(out[:, :, 1] * 1.03, 0, 255)
    return np.clip(out, 0, 255).astype(np.uint8)


def _grade_deepfake(frame: np.ndarray) -> np.ndarray:
    """Focal-region hue shift + noise injection — classic AI repost pattern."""
    out = frame.copy()
    h, w = out.shape[:2]
    cx, cy = w // 2, h // 2
    r = int(min(h, w) * 0.35)
    roi = out[cy - r:cy + r, cx - r:cx + r].copy()
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV).astype(np.int16)
    hsv[:, :, 0] = (hsv[:, :, 0] + 30) % 180
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] + 20, 0, 255)
    out[cy - r:cy + r, cx - r:cx + r] = cv2.cvtColor(
        np.clip(hsv, 0, 255).astype(np.uint8), cv2.COLOR_HSV2BGR
    )
    # Noise injection (low amplitude)
    noise = np.random.normal(0, 4, out.shape).astype(np.float32)
    out = np.clip(out.astype(np.float32) + noise, 0, 255).astype(np.uint8)
    # Re-encode artefact simulation: downscale + upscale
    small = cv2.resize(out, (int(w * 0.95), int(h * 0.95)))
    out = cv2.resize(small, (w, h))
    return out


def _grade_subtle(frame: np.ndarray) -> np.ndarray:
    """Minimal change — tiny brightness bump + 1px gaussian blur."""
    out = cv2.convertScaleAbs(frame, alpha=1.02, beta=3)
    return cv2.GaussianBlur(out, (3, 3), 0.5)


PRESETS = {
    "instagram": _grade_instagram,
    "youtube":   _grade_youtube,
    "deepfake":  _grade_deepfake,
    "subtle":    _grade_subtle,
}


# ── image ────────────────────────────────────────────────────────────────────

def modify_image(src: Path, preset: str, out: Path) -> None:
    frame = cv2.imread(str(src))
    if frame is None:
        sys.exit(f"ERROR: cannot read {src}")
    result = PRESETS[preset](frame)
    ext = out.suffix.lower()
    if ext in {".jpg", ".jpeg"}:
        cv2.imwrite(str(out), result, [cv2.IMWRITE_JPEG_QUALITY, 92])
    else:
        cv2.imwrite(str(out), result)
    print(f"  Image saved  → {out}")


# ── video ────────────────────────────────────────────────────────────────────

def modify_video(src: Path, preset: str, out: Path) -> None:
    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        sys.exit(f"ERROR: cannot open {src}")

    fps   = cap.get(cv2.CAP_PROP_FPS) or 30
    w     = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h     = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    # Use mp4v for .mp4, otherwise let OpenCV pick
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    tmp    = out.with_suffix(".tmp.mp4")
    writer = cv2.VideoWriter(str(tmp), fourcc, fps, (w, h))

    fn   = PRESETS[preset]
    done = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        writer.write(fn(frame))
        done += 1
        if done % 30 == 0:
            pct = int(done / max(total, 1) * 100)
            print(f"  … {pct}%  ({done}/{total} frames)", end="\r")

    cap.release()
    writer.release()
    tmp.rename(out)
    print(f"\n  Video saved  → {out}")


# ── main ─────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Apply AI-style modifications to any image/video.")
    parser.add_argument("input", help="Path to your original file")
    parser.add_argument("--preset", choices=list(PRESETS), default="instagram",
                        help="Modification style (default: instagram)")
    args = parser.parse_args()

    src = Path(args.input).resolve()
    if not src.exists():
        sys.exit(f"ERROR: file not found — {src}")

    out = src.with_name(f"{src.stem}_ai_modified{src.suffix}")
    print(f"\n{'━'*55}")
    print(f"  Input   : {src.name}")
    print(f"  Preset  : {args.preset}")
    print(f"  Output  : {out.name}")
    print(f"{'━'*55}")

    ext = src.suffix.lower()
    if ext in {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"}:
        modify_video(src, args.preset, out)
    elif ext in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
        modify_image(src, args.preset, out)
    else:
        sys.exit(f"ERROR: unsupported file type {ext}")

    print(f"\n  ✅  Done — upload '{out.name}' via Scan Upload in the dashboard.")
    print(f"     The system will detect it matches your original and ask you to")
    print(f"     Allow or Block the usage.\n")


if __name__ == "__main__":
    main()
