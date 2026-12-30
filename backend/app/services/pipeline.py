"""
Core business logic: enrollment, original-content registration, and the
scan → case pipeline.

Every scanned piece of content goes through TWO detectors:

  A. Likeness (face) pass — is an enrolled PERSON's face in it?
       frames → faces → ArcFace embeddings → Qdrant face search
       → deepfake score → Case(case_type="likeness")

  B. Content-reuse pass — is it a copy of someone's registered ORIGINAL,
     possibly with AI edits added?
       frames → perceptual hash → Qdrant fingerprint search
       → align with the original keyframe → locate edited regions
       → Case(case_type="content_reuse", modified_ratio, comparison image)

Both kinds of case start in `pending_review` (a human confirms before the
owner is alerted) and then follow the same Allow / Block flow.
"""
from __future__ import annotations

import hashlib
import logging
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ..audit import audit
from ..config import settings
from ..models import Case, CaseStatus, CaseType, FaceTemplate, OriginalContent, ScanJob, User
from .audio_fingerprint import find_audio_matches, get_audio_store, index_audio
from .clip_similarity import get_clip_matcher
from .deepfake import crop_face, get_deepfake_detector
from .deepfake_hf import get_hf_deepfake_detector
from .face_engine import get_face_engine
from .fingerprint import HASH_BITS, FrameHit, get_fingerprint_store, phash, score_to_similarity
from .media import MediaError, decode_image_bytes, file_sha256, probe, sample_frames, storage_path
from .tamper import EditResult, compare, comparison_image, verify
from .vector_store import get_vector_store

log = logging.getLogger(__name__)
MAX_CROPS_FOR_DEEPFAKE = 8
MAX_PAIRS_TO_DIFF = 5  # how many matched frame pairs to run edit-localisation on
KEYFRAME_WIDTH = 960


# ---- Enrollment (faces) ------------------------------------------------------
def enroll_photos(db: Session, user: User, photos: list[tuple[str, bytes]]) -> tuple[int, list[str]]:
    """Turn the owner's selfies into face templates.

    Each photo must contain exactly one clear, large face. Raw photos are
    discarded after embedding — only the 512-d vector is stored.

    Returns (accepted_count, list_of_rejection_reasons).
    """
    engine, store = get_face_engine(), get_vector_store()
    accepted, rejected = 0, []
    for name, data in photos:
        try:
            faces = engine.detect(decode_image_bytes(data))
        except MediaError as e:
            rejected.append(f"{name}: {e}")
            continue
        if len(faces) != 1:
            rejected.append(f"{name}: expected exactly 1 face, found {len(faces)}")
            continue
        f = faces[0]
        if f.det_score < settings.min_enroll_det_score:
            rejected.append(f"{name}: face not clear enough (score {f.det_score:.2f})")
            continue
        if f.size_px < settings.min_face_px:
            rejected.append(f"{name}: face too small ({f.size_px}px)")
            continue
        tpl = FaceTemplate(id=str(uuid.uuid4()), user_id=user.id, det_score=f.det_score)
        db.add(tpl)
        store.add(tpl.id, user.id, f.embedding)
        accepted += 1
    if accepted:
        user.is_enrolled = True
        audit(db, user.id, "enroll", "user", user.id, accepted=accepted)
    db.commit()
    return accepted, rejected


# ---- Original content registration ------------------------------------------
def _keyframe_path(content_id: str, frame_idx: int) -> Path:
    """Where the downscaled keyframe of an original is stored."""
    return storage_path("originals", content_id, f"{frame_idx:05d}.jpg")


def register_original(db: Session, owner: User, path: Path, title: str, original_url: str | None) -> OriginalContent:
    """Register a video/image the owner created, so reposts of it can be detected.

    Steps: hash the file (proof of what/when) → sample keyframes (2 per second)
    → perceptual-hash each keyframe into Qdrant → keep small keyframe JPEGs
    for the side-by-side comparison shown to the owner later.

    Anti-abuse: if the same file, or mostly the same frames, were already
    registered by ANOTHER user, registration is refused (409) and needs
    manual review — this stops people claiming content that isn't theirs.
    """
    media_type, duration = probe(path)
    sha = file_sha256(path)
    clash = db.query(OriginalContent).filter(OriginalContent.file_sha256 == sha,
                                             OriginalContent.owner_id != owner.id).first()
    if clash:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "This exact file is already registered by another user. Contact support to dispute.")

    n = 1 if media_type == "image" else max(1, min(settings.original_frames_max,
                                                   int(duration * settings.original_fps_sample)))
    frames = sample_frames(path, n)

    store = get_fingerprint_store()
    other_owner_hits = sum(
        1 for _, f in frames
        if any(h.owner_id != owner.id for h in store.search(f, settings.fingerprint_strict_hamming, limit=1))
    )
    if other_owner_hits >= max(1, len(frames) // 2):
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Most of this content matches an original registered earlier by another user. "
                            "Contact support to dispute ownership.")

    content = OriginalContent(id=str(uuid.uuid4()), owner_id=owner.id, title=title, original_url=original_url,
                              media_type=media_type, file_sha256=sha, duration_s=duration)
    fps: list[tuple[int, float, np.ndarray]] = []
    for idx, (ts, frame) in enumerate(frames):
        h, w = frame.shape[:2]
        small = cv2.resize(frame, (KEYFRAME_WIDTH, int(h * KEYFRAME_WIDTH / w))) if w > KEYFRAME_WIDTH else frame
        cv2.imwrite(str(_keyframe_path(content.id, idx)), small, [cv2.IMWRITE_JPEG_QUALITY, 92])
        fps.append((idx, ts, phash(frame)))
    store.add_frames(owner.id, content.id, fps)
    content.frames_indexed = len(fps)

    # Audio fingerprint (video only — runs in background, failure does not block registration)
    if media_type == "video":
        try:
            audio_segs = index_audio(path, owner.id, content.id)
            log.info("audio fingerprint: %d segments indexed for %s", audio_segs, content.id)
        except Exception:
            log.exception("audio fingerprinting failed for %s — visual-only fingerprint stored", content.id)

    db.add(content)
    audit(db, owner.id, "original.register", "original", content.id, sha256=sha, frames=len(fps))
    db.commit()
    return content


def delete_original(db: Session, content: OriginalContent) -> None:
    """Unregister an original: drop fingerprints and keyframes (cases keep their evidence copies)."""
    import shutil

    get_fingerprint_store().delete_content(content.id)
    try:
        get_audio_store().delete_content(content.id)
    except Exception:
        pass
    shutil.rmtree(Path(settings.storage_dir, "originals", content.id), ignore_errors=True)
    audit(db, content.owner_id, "original.delete", "original", content.id)
    db.delete(content)
    db.commit()


# ---- Scanning: pass A (faces) -------------------------------------------------
@dataclass
class _PersonHits:
    """Accumulates face evidence for one enrolled person within one scan."""

    best_score: float = 0.0
    frames: set[int] = field(default_factory=set)
    best_frame: np.ndarray | None = None
    best_bbox: tuple[int, int, int, int] | None = None
    best_ts: float = 0.0
    crops: list[np.ndarray] = field(default_factory=list)


def _save_face_evidence(case_id: str, frame: np.ndarray, bbox, similarity: float, ts: float) -> tuple[str, str]:
    """Write the annotated evidence frame and return (path, sha256)."""
    img = frame.copy()
    x1, y1, x2, y2 = bbox
    cv2.rectangle(img, (x1, y1), (x2, y2), (0, 0, 255), 3)
    cv2.putText(img, f"match {similarity:.2f} @ {ts:.1f}s", (x1, max(20, y1 - 10)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
    return _write_evidence(case_id, "frame.jpg", img)


def _write_evidence(case_id: str, name: str, img: np.ndarray) -> tuple[str, str]:
    """Save an evidence image and return (path, sha256 of the saved bytes)."""
    path = storage_path("evidence", case_id, name)
    cv2.imwrite(str(path), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return str(path), hashlib.sha256(path.read_bytes()).hexdigest()


def _get_best_deepfake_detector():
    """Return the best available deepfake detector: HF model → ONNX → None."""
    hf = get_hf_deepfake_detector()
    if hf.available:
        return hf
    return get_deepfake_detector()


def _likeness_pass(db: Session, job: ScanJob, frames) -> tuple[int, int]:
    """Pass A: find enrolled faces. Returns (faces_found, cases_opened)."""
    engine, store, detector = get_face_engine(), get_vector_store(), _get_best_deepfake_detector()
    hits: dict[str, _PersonHits] = {}
    faces_found = 0
    for frame_idx, (ts, frame) in enumerate(frames):
        for face in engine.detect(frame):
            faces_found += 1
            for m in store.search(face.embedding, settings.face_match_threshold, limit=3):
                h = hits.setdefault(m.user_id, _PersonHits())
                h.frames.add(frame_idx)
                if len(h.crops) < MAX_CROPS_FOR_DEEPFAKE:
                    h.crops.append(crop_face(frame, face.bbox))
                if m.score > h.best_score:
                    h.best_score, h.best_frame, h.best_bbox, h.best_ts = m.score, frame, face.bbox, ts
                break  # one identity per face: take the best match only

    opened = 0
    for user_id, h in hits.items():
        if len(h.frames) < settings.min_matched_frames:
            continue
        if _open_case_exists(db, user_id, job.content_url, CaseType.LIKENESS):
            continue
        case = Case(id=str(uuid.uuid4()), case_type=CaseType.LIKENESS, scan_job_id=job.id, owner_id=user_id,
                    platform=job.platform, content_url=job.content_url, similarity=round(h.best_score, 4),
                    matched_frames=len(h.frames), deepfake_score=detector.score(h.crops))
        case.evidence_frame_path, case.evidence_sha256 = _save_face_evidence(
            case.id, h.best_frame, h.best_bbox, h.best_score, h.best_ts)
        db.add(case)
        audit(db, "system", "case.opened", "case", case.id, type=CaseType.LIKENESS,
              similarity=case.similarity, deepfake_score=case.deepfake_score, job=job.id)
        opened += 1
    return faces_found, opened


# ---- Matching against registered originals (shared by scans and the publish gate) --
@dataclass
class OriginalMatch:
    """A registered original found inside a piece of content."""

    content: OriginalContent
    matched_frames: int
    similarity: float  # 0..1 fingerprint similarity (1 = identical)
    edit: EditResult | None  # where/how much the copy was changed
    keyframe: np.ndarray | None  # original keyframe the edit was measured against
    mirrored: bool
    via_fingerprint: bool  # False = found only through the watermark


def _keyframe_loader():
    """Return a cached loader for originals' keyframes."""
    cache: dict[tuple[str, int], np.ndarray | None] = {}

    def load(cid: str, idx: int) -> np.ndarray | None:
        if idx < 0:
            return None
        if (cid, idx) not in cache:
            path = Path(settings.storage_dir, "originals", cid, f"{idx:05d}.jpg")
            cache[(cid, idx)] = cv2.imread(str(path)) if path.exists() else None
        return cache[(cid, idx)]

    return load


def find_original_matches(db: Session, frames, known_content_ids: tuple[str, ...] = ()) -> list[OriginalMatch]:
    """Find which registered originals appear in `frames` and how much each was edited.

    Two-stage matching (standard copy-detection design):
      1. RECALL  — pHash vector search with a loose radius returns candidate original frames.
      2. PRECISION — ORB geometric verification: many keypoints must agree on one
         transform AND spread across the frame. This survives crops/resizes/edits
         but rejects unrelated videos that merely share a logo or caption.

    `known_content_ids` are originals already identified another way (the
    invisible watermark). They are always returned, even if the fingerprint
    stage missed them (e.g. heavy recolouring), using each frame's nearest
    keyframe of that original for the edit comparison.
    """
    store, keyframe = get_fingerprint_store(), _keyframe_loader()
    strict_score = HASH_BITS - 2 * settings.fingerprint_strict_hamming
    # content_id → list of (suspect_frame, verified_hit)
    hits: dict[str, list[tuple[np.ndarray, FrameHit]]] = defaultdict(list)
    for _, frame in frames:
        verified: set[str] = set()
        for h in store.search(frame, settings.fingerprint_max_hamming, limit=5):
            if h.content_id in verified:
                continue
            ok = h.score >= strict_score
            if not ok:
                kf = keyframe(h.content_id, h.frame_idx)
                ok = kf is not None and verify(kf, cv2.flip(frame, 1) if h.mirrored else frame).same_content
            if ok:
                verified.add(h.content_id)
                hits[h.content_id].append((frame, h))

    need = 1 if len(frames) <= 2 else settings.reuse_min_matched_frames
    by_fingerprint = {cid for cid, pairs in hits.items() if len(pairs) >= need}
    for cid in known_content_ids:
        if cid not in by_fingerprint:
            hits[cid] = [(f, h) for _, f in frames if (h := store.nearest_in_content(f, cid))]

    # CLIP semantic matching: check content that passed fingerprint search but
    # scored in the ambiguous zone (might be a style-transfer or AI-regen).
    clip = get_clip_matcher() if settings.use_clip_matching else None
    if clip and clip.available:
        query_frames = [f for _, f in frames[:8]]  # sample up to 8 frames
        for cid in list(by_fingerprint):
            pairs = hits.get(cid, [])
            if not pairs:
                continue
            ref_frames = [frame for frame, _ in pairs[:4]]
            match, sim = clip.frames_match(query_frames, ref_frames, settings.clip_match_threshold)
            if not match and sim < 0.60:
                by_fingerprint.discard(cid)  # too semantically different — drop it
                log.debug("CLIP dropped false positive cid=%s (sim=%.3f)", cid, sim)

    results: list[OriginalMatch] = []
    for cid in by_fingerprint | set(known_content_ids):
        pairs = hits.get(cid) or []
        original = db.get(OriginalContent, cid)
        if original is None or not pairs:
            continue
        # Localise edits on the best-matching pairs; keep the most-edited one as evidence.
        # Each frame is compared with its matched keyframe AND the neighbouring keyframes,
        # keeping the closest — so normal motion between keyframes isn't mistaken for an
        # edit, while a real edit differs from all of them.
        best = None
        for frame, hit in sorted(pairs, key=lambda p: -p[1].score)[:MAX_PAIRS_TO_DIFF]:
            suspect = cv2.flip(frame, 1) if hit.mirrored else frame
            closest = None
            for nidx in (hit.frame_idx - 1, hit.frame_idx, hit.frame_idx + 1):
                kf = keyframe(cid, nidx)
                if kf is None:
                    continue
                res = compare(kf, suspect)
                if closest is None or res.changed_ratio < closest[1].changed_ratio:
                    closest = (kf, res, hit)
            if closest and (best is None or closest[1].changed_ratio > best[1].changed_ratio):
                best = closest
        kf, res, hit = best if best else (None, None, pairs[0][1])
        results.append(OriginalMatch(
            content=original, matched_frames=len(pairs),
            similarity=float(np.mean([score_to_similarity(h.score) for _, h in pairs])),
            edit=res, keyframe=kf, mirrored=hit.mirrored, via_fingerprint=cid in by_fingerprint))
    return results


# ---- Scanning: pass B (original content / AI edits) ----------------------------
def _content_reuse_pass(db: Session, job: ScanJob, frames) -> int:
    """Pass B: open a case for every registered original found in the scanned content.

    Originals are found by fingerprint and also by the invisible watermark
    (protected content), so a copy is caught even if one of the two layers
    was destroyed.

    Content-reuse cases skip the reviewer step: the original owner is notified
    immediately so they can Allow or Block without waiting for a human review.
    """
    from .notifier import notify_owner_of_case

    marked = _content_ids_from_watermark(db, [f for _, f in frames])

    # Audio-only matches (same song / audio track over different video)
    audio_matches: dict[str, float] = {}
    try:
        audio_matches = find_audio_matches(_job_path(job))
    except Exception:
        log.exception("audio match pass failed for job %s — skipping audio check", job.id)

    opened = 0
    # Combine visual matches with audio-only matches
    visual_match_ids = set()
    visual_results = find_original_matches(db, frames, marked)
    for m in visual_results:
        visual_match_ids.add(m.content.id)

    # Open cases for audio-only hits not already caught by visual fingerprint
    for content_id, audio_sim in audio_matches.items():
        if content_id in visual_match_ids:
            continue  # already handled below
        original = db.get(OriginalContent, content_id)
        if not original:
            continue
        if job.content_url and original.original_url and job.content_url.rstrip("/") == original.original_url.rstrip("/"):
            continue
        if _open_case_exists(db, original.owner_id, job.content_url, CaseType.CONTENT_REUSE):
            continue
        from .notifier import notify_owner_of_case
        case = Case(id=str(uuid.uuid4()), case_type=CaseType.CONTENT_REUSE, scan_job_id=job.id,
                    owner_id=original.owner_id, platform=job.platform, content_url=job.content_url,
                    original_content_id=original.id, similarity=round(audio_sim, 4),
                    matched_frames=0, modified_ratio=round(1.0 - audio_sim, 4),
                    is_modified=True, status=CaseStatus.AWAITING_OWNER,
                    reviewed_at=datetime.now(timezone.utc))
        db.add(case)
        audit(db, "system", "case.opened", "case", case.id, type=CaseType.CONTENT_REUSE,
              original=content_id, via_audio=True, audio_sim=audio_sim, job=job.id, auto_reviewed=True)
        db.flush()
        owner = db.get(User, original.owner_id)
        notify_owner_of_case(owner, case)
        log.info("audio-only content_reuse case %s opened, owner notified", case.id)
        opened += 1

    for m in visual_results:
        original = m.content
        if job.content_url and original.original_url and job.content_url.rstrip("/") == original.original_url.rstrip("/"):
            continue  # this IS the owner's own post
        if _open_case_exists(db, original.owner_id, job.content_url, CaseType.CONTENT_REUSE):
            continue
        ratio = m.edit.changed_ratio if m.edit else 0.0
        case = Case(id=str(uuid.uuid4()), case_type=CaseType.CONTENT_REUSE, scan_job_id=job.id,
                    owner_id=original.owner_id, platform=job.platform, content_url=job.content_url,
                    original_content_id=original.id, similarity=round(m.similarity, 4),
                    matched_frames=m.matched_frames, modified_ratio=round(ratio, 4),
                    is_modified=ratio >= settings.edit_min_ratio,
                    status=CaseStatus.AWAITING_OWNER,
                    reviewed_at=datetime.now(timezone.utc))
        if m.edit is not None:
            case.comparison_path, case.evidence_sha256 = _write_evidence(
                case.id, "comparison.jpg", comparison_image(m.keyframe, m.edit))
            case.evidence_frame_path = case.comparison_path
        db.add(case)
        audit(db, "system", "case.opened", "case", case.id, type=CaseType.CONTENT_REUSE, original=original.id,
              modified_ratio=case.modified_ratio, mirrored=m.mirrored, via_fingerprint=m.via_fingerprint,
              via_watermark=original.id in marked, job=job.id, auto_reviewed=True)
        db.flush()
        owner = db.get(User, original.owner_id)
        link = notify_owner_of_case(owner, case)
        log.info("content_reuse case %s: owner %s notified immediately (auto-review). link=%s",
                 case.id, original.owner_id, link)
        opened += 1
    return opened


def _content_ids_from_watermark(db: Session, frames: list[np.ndarray]) -> tuple[str, ...]:
    """Originals whose invisible watermark is present in these frames (only ids that exist in the DB)."""
    from .watermark import decode_frames

    ids = decode_frames(frames[: settings.frames_per_video])
    if not ids:
        return ()
    rows = db.query(OriginalContent.id).filter(OriginalContent.mark_id.in_(ids)).all()
    return tuple(r[0] for r in rows)


def run_scan(db: Session, job_id: str) -> ScanJob:
    """Execute one ScanJob end-to-end (both passes) and open Cases.

    Safe to call from a Celery worker or a FastAPI background task. Any error
    marks the job `failed` with the message instead of crashing the worker.
    """
    job = db.get(ScanJob, job_id)
    if job is None:
        raise ValueError(f"ScanJob {job_id} not found")
    job.status = "processing"
    db.commit()

    try:
        frames = sample_frames(_job_path(job), settings.frames_per_video)
        faces_found, opened_a = _likeness_pass(db, job, frames)
        opened_b = _content_reuse_pass(db, job, frames)
        job.faces_found, job.cases_opened, job.status = faces_found, opened_a + opened_b, "done"
    except Exception as e:  # noqa: BLE001 — record any failure on the job
        log.exception("scan %s failed", job_id)
        db.rollback()
        job = db.get(ScanJob, job_id)
        job.status, job.error = "failed", str(e)[:2000]
    job.finished_at = datetime.now(timezone.utc)
    db.commit()
    return job


def _job_path(job: ScanJob) -> Path:
    """Resolve the local media file for a job."""
    if not job.local_path:
        raise MediaError("Job has no media file")
    return Path(job.local_path)


def _open_case_exists(db: Session, user_id: str, content_url: str | None, case_type: str) -> bool:
    """Avoid duplicate cases for the same owner + same post + same case type."""
    if not content_url:
        return False
    return db.query(Case).filter(
        Case.owner_id == user_id, Case.content_url == content_url, Case.case_type == case_type,
        Case.status.notin_([CaseStatus.DISMISSED, CaseStatus.REMOVED]),
    ).first() is not None
