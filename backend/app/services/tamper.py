"""
Edit localisation — "what did they change in my original?"

Given an original keyframe and the matching frame from a suspicious repost:
  1. ALIGN: ORB keypoints + RANSAC homography warp the repost onto the
     original's geometry (undoes resize, small crops, zoom, slight rotation).
     Falls back to a plain resize if too few features match.
  2. NORMALISE colours (per-channel mean/std) so a global filter or
     brightness change isn't mistaken for an edit.
  3. DIFF: blurred absolute difference → threshold → morphology to drop
     compression noise → connected regions = edited areas.

Output: share of the frame that changed, boxes around each edited region,
and a side-by-side comparison image for the owner and the evidence PDF.

This finds WHERE content was altered (added objects, swapped faces, new
backgrounds, inserted text). Whether the new pixels are AI-generated is
judged by the reviewer and, if configured, the deepfake model.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from ..config import settings

WORK_WIDTH = 640  # analyse at this width: fast and robust to resolution differences
MIN_INLIERS = 12
MIN_REGION_FRAC = 0.002  # ignore change blobs smaller than 0.2% of the frame
TEXTURE_GRAD = 40.0  # Sobel magnitude above which a pixel counts as 'structure' for verification


@dataclass
class EditResult:
    """Result of comparing one original frame with one repost frame."""

    changed_ratio: float  # 0..1 share of the comparable area that changed
    boxes: list[tuple[int, int, int, int]]  # (x, y, w, h) in original-frame coords
    aligned: np.ndarray  # repost warped into original geometry
    mask: np.ndarray  # uint8 0/255 changed-pixel mask
    method: str  # "homography" | "resize"


def _resize_to_width(img: np.ndarray, width: int) -> np.ndarray:
    """Resize keeping aspect ratio."""
    h, w = img.shape[:2]
    return cv2.resize(img, (width, max(1, int(h * width / w))), interpolation=cv2.INTER_AREA)


@dataclass
class Verification:
    """Outcome of verifying that a candidate repost frame really is a copy of an original frame."""

    inliers: int  # keypoints agreeing on one geometric transform
    overlap: float  # share of the original frame covered by the aligned repost
    agreement: float  # share of the overlapping pixels that match after alignment + colour matching

    @property
    def same_content(self) -> bool:
        """True when the frames are genuinely the same footage.

        Three independent conditions:
          * geometry  — enough keypoints agree on ONE transform (survives crop/resize/edits);
          * overlap   — the aligned repost covers most of the original (not just a logo-sized patch);
          * pixels    — after alignment most of the overlap actually looks the same. An AI edit
                        changes a region, not the whole frame, so a real copy keeps high agreement,
                        while an unrelated video that shares a logo, caption or layout does not.
        """
        return (self.inliers >= settings.verify_min_inliers and self.overlap >= settings.verify_min_overlap
                and self.agreement >= settings.verify_min_agreement)


def verify(original_bgr: np.ndarray, suspect_bgr: np.ndarray) -> Verification:
    """Precision check for a pHash candidate: is `suspect` really a copy of `original`?"""
    original = _resize_to_width(original_bgr, WORK_WIDTH)
    suspect = _resize_to_width(suspect_bgr, WORK_WIDTH)
    H, inliers = _homography(original, suspect)
    if H is None or inliers < MIN_INLIERS:
        return Verification(inliers, 0.0, 0.0)
    h, w = original.shape[:2]
    aligned = cv2.warpPerspective(suspect, H, (w, h))
    valid = cv2.erode(cv2.warpPerspective(np.full(suspect.shape[:2], 255, np.uint8), H, (w, h)),
                      np.ones((7, 7), np.uint8))
    m = valid > 0
    overlap = float(m.mean())
    if overlap == 0:
        return Verification(inliers, 0.0, 0.0)
    aligned = _match_colours(aligned, original, valid)
    a = cv2.GaussianBlur(original, (5, 5), 0)
    b = cv2.GaussianBlur(aligned, (5, 5), 0)
    # Judge agreement only where the original has STRUCTURE (edges/texture). Flat areas — sky,
    # walls, plain backgrounds — look alike in unrelated videos and would inflate the score.
    ga = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY)
    grad = cv2.magnitude(cv2.Sobel(ga, cv2.CV_32F, 1, 0), cv2.Sobel(ga, cv2.CV_32F, 0, 1))
    textured = m & (grad > TEXTURE_GRAD)
    if textured.sum() < 500:
        return Verification(inliers, overlap, 0.0)
    diff = np.abs(a.astype(np.int16) - b.astype(np.int16)).max(axis=2)
    agreement = float((diff[textured] < settings.edit_pixel_threshold).mean())
    return Verification(inliers, overlap, agreement)


def _homography(original: np.ndarray, suspect: np.ndarray) -> tuple[np.ndarray | None, int]:
    """ORB + RANSAC homography mapping suspect → original. Returns (H or None, inlier_count)."""
    g1 = cv2.cvtColor(original, cv2.COLOR_BGR2GRAY)
    g2 = cv2.cvtColor(suspect, cv2.COLOR_BGR2GRAY)
    orb = cv2.ORB_create(nfeatures=2000)
    k1, d1 = orb.detectAndCompute(g1, None)
    k2, d2 = orb.detectAndCompute(g2, None)
    if d1 is None or d2 is None or len(k1) < MIN_INLIERS or len(k2) < MIN_INLIERS:
        return None, 0
    matches = sorted(cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(d2, d1), key=lambda m: m.distance)[:500]
    if len(matches) < MIN_INLIERS:
        return None, 0
    src = np.float32([k2[m.queryIdx].pt for m in matches]).reshape(-1, 1, 2)
    dst = np.float32([k1[m.trainIdx].pt for m in matches]).reshape(-1, 1, 2)
    H, inliers = cv2.findHomography(src, dst, cv2.RANSAC, 4.0)
    if H is None or inliers is None or not _sane(H):
        return None, 0
    return H, int(inliers.sum())


def align(original: np.ndarray, suspect: np.ndarray) -> tuple[np.ndarray, np.ndarray, str]:
    """Warp `suspect` onto `original`. Returns (aligned, valid_mask, method)."""
    h, w = original.shape[:2]
    H, n_inliers = _homography(original, suspect)
    if H is not None and n_inliers >= MIN_INLIERS:
        aligned = cv2.warpPerspective(suspect, H, (w, h))
        valid = cv2.warpPerspective(np.full(suspect.shape[:2], 255, np.uint8), H, (w, h))
        return aligned, cv2.erode(valid, np.ones((7, 7), np.uint8)), "homography"
    return cv2.resize(suspect, (w, h)), np.full((h, w), 255, np.uint8), "resize"


def _sane(H: np.ndarray) -> bool:
    """Reject degenerate homographies (extreme scale/shear from bad matches)."""
    det = np.linalg.det(H[:2, :2])
    return 0.25 < abs(det) < 4.0 and abs(H[2, 0]) < 0.002 and abs(H[2, 1]) < 0.002


def _match_colours(src: np.ndarray, ref: np.ndarray, valid: np.ndarray) -> np.ndarray:
    """Shift/scale each channel of `src` to the mean/std of `ref` inside `valid`."""
    out = src.astype(np.float32)
    m = valid > 0
    if m.sum() < 100:
        return src
    for c in range(3):
        s, r = out[..., c][m], ref[..., c][m].astype(np.float32)
        out[..., c] = (out[..., c] - s.mean()) / (s.std() + 1e-6) * r.std() + r.mean()
    return np.clip(out, 0, 255).astype(np.uint8)


def compare(original_bgr: np.ndarray, suspect_bgr: np.ndarray) -> EditResult:
    """Locate regions where `suspect_bgr` differs from `original_bgr`."""
    original = _resize_to_width(original_bgr, WORK_WIDTH)
    suspect = _resize_to_width(suspect_bgr, WORK_WIDTH)
    aligned, valid, method = align(original, suspect)
    aligned = _match_colours(aligned, original, valid)

    a = cv2.GaussianBlur(original, (5, 5), 0).astype(np.int16)
    b = cv2.GaussianBlur(aligned, (5, 5), 0).astype(np.int16)
    diff = np.abs(a - b).max(axis=2).astype(np.uint8)
    diff[valid == 0] = 0
    _, mask = cv2.threshold(diff, settings.edit_pixel_threshold, 255, cv2.THRESH_BINARY)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))  # drop codec speckle
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))  # merge edit blobs

    area = original.shape[0] * original.shape[1]
    boxes, keep = [], np.zeros_like(mask)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    for i in range(1, n):
        x, y, w, h, px = stats[i]
        if px >= MIN_REGION_FRAC * area:
            boxes.append((int(x), int(y), int(w), int(h)))
            keep[labels == i] = 255
    valid_px = max(1, int((valid > 0).sum()))
    ratio = float((keep > 0).sum() / valid_px)
    return EditResult(ratio, boxes, aligned, keep, method)


def comparison_image(original_bgr: np.ndarray, result: EditResult) -> np.ndarray:
    """Build a 3-panel image: ORIGINAL | REPOST (edits boxed) | CHANGES (red overlay)."""
    original = _resize_to_width(original_bgr, WORK_WIDTH)
    repost = result.aligned.copy()
    for x, y, w, h in result.boxes:
        cv2.rectangle(repost, (x, y), (x + w, y + h), (0, 0, 255), 3)
    overlay = original.copy()
    overlay[result.mask > 0] = (0.4 * overlay[result.mask > 0] + 0.6 * np.array([0, 0, 255])).astype(np.uint8)
    panels = []
    for img, label in ((original, "ORIGINAL"), (repost, "REPOST"), (overlay, f"CHANGED {result.changed_ratio:.0%}")):
        img = img.copy()
        cv2.rectangle(img, (0, 0), (img.shape[1], 34), (0, 0, 0), -1)
        cv2.putText(img, label, (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        panels.append(img)
    gap = np.full((original.shape[0], 8, 3), 255, np.uint8)
    return np.hstack([panels[0], gap, panels[1], gap, panels[2]])
