"""
Scanning endpoints — submit content to check for enrolled faces.

POST /api/v1/scans/upload    upload a video/image file (+ the post URL it came from)
POST /api/v1/scans/url       a direct media URL (mp4/jpg/png)
POST /api/v1/scans/youtube   a YouTube video URL (thumbnail scan via official API)
GET  /api/v1/scans/{id}      job status
"""
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..limiter import limiter
from ..models import Role, ScanJob, User
from ..schemas import ScanJobOut, ScanUrlIn, ScanYouTubeIn
from ..security import get_current_user
from ..services import youtube
from ..services.media import IMAGE_EXT, VIDEO_EXT, MediaError, download, storage_path
from ..workers import enqueue_scan

router = APIRouter(prefix="/api/v1/scans", tags=["scans"])

# Magic-byte signatures for allowed media types
_EXT_MAGIC: dict[str, bytes | tuple[bytes, ...]] = {
    ".jpg":  b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
    ".png":  b"\x89PNG",
    ".gif":  b"GIF8",
    ".webp": b"RIFF",   # first 4 bytes; bytes 8-12 must be WEBP (checked below)
    ".mp4":  b"",       # checked via ftyp box at offset 4
    ".m4v":  b"",
    ".mov":  b"",
    ".avi":  b"RIFF",
    ".mkv":  b"\x1a\x45\xdf\xa3",
}


def _magic_ok(path: Path, ext: str) -> bool:
    """Return True if the file's magic bytes match the declared extension."""
    with open(path, "rb") as f:
        header = f.read(16)
    if ext in {".jpg", ".jpeg"}:
        return header[:3] == b"\xff\xd8\xff"
    if ext == ".png":
        return header[:4] == b"\x89PNG"
    if ext == ".gif":
        return header[:4] == b"GIF8"
    if ext == ".webp":
        return header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    if ext in {".mp4", ".m4v", ".mov"}:
        # ISO base media: ftyp box at bytes 4-8
        return header[4:8] == b"ftyp" or header[4:8] in (b"moov", b"wide", b"free", b"mdat")
    if ext == ".avi":
        return header[:4] == b"RIFF" and header[8:12] == b"AVI "
    if ext == ".mkv":
        return header[:4] == b"\x1a\x45\xdf\xa3"
    return True  # unrecognised extension — extension check already passed above


def _new_job(db: Session, user: User, **kw) -> ScanJob:
    """Persist a queued ScanJob."""
    job = ScanJob(id=str(uuid.uuid4()), submitted_by=user.id, **kw)
    db.add(job)
    db.commit()
    return job


@router.post("/upload", response_model=ScanJobOut, status_code=202)
@limiter.limit("10/minute")
async def scan_upload(request: Request, background: BackgroundTasks,
                      file: UploadFile = File(..., description="Video or image to check"),
                      content_url: str | None = Form(None, description="Public link of the post, if any"),
                      platform: str = Form("other", pattern="^(youtube|instagram|other)$"),
                      user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ScanJob:
    """Upload content (e.g. a screen recording of a suspicious reel) and scan it asynchronously.

    Returns 202 with a job; poll GET /scans/{id} for the result.
    """
    ext = Path(file.filename or "").suffix.lower()
    if ext not in IMAGE_EXT | VIDEO_EXT:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, f"Unsupported file type '{ext}'")
    dest = storage_path("uploads", f"{uuid.uuid4()}{ext}")
    limit, size = settings.max_upload_mb * 1024 * 1024, 0
    with open(dest, "wb") as out:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                out.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "File too large")
            out.write(chunk)
    if not _magic_ok(dest, ext):
        dest.unlink(missing_ok=True)
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                            f"File content does not match declared extension '{ext}'")
    job = _new_job(db, user, source_type="upload", platform=platform, content_url=content_url, local_path=str(dest))
    enqueue_scan(job.id, background)
    return job


@router.post("/url", response_model=ScanJobOut, status_code=202)
def scan_url(body: ScanUrlIn, background: BackgroundTasks,
             user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ScanJob:
    """Download a direct media URL (SSRF-protected, size-capped) and scan it."""
    try:
        path = download(str(body.media_url))
    except MediaError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    job = _new_job(db, user, source_type="url", platform=body.platform,
                   content_url=str(body.content_url or body.media_url), local_path=str(path))
    enqueue_scan(job.id, background)
    return job


@router.post("/youtube", response_model=ScanJobOut, status_code=202)
def scan_youtube(body: ScanYouTubeIn, background: BackgroundTasks,
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ScanJob:
    """Scan a YouTube video's thumbnail via the official Data API.

    For full-video checks, upload a screen recording to /scans/upload with
    platform=youtube and the video URL as content_url.
    """
    try:
        info = youtube.get_video(youtube.extract_video_id(str(body.video_url)))
        if not info["thumbnail_url"]:
            raise MediaError("Video has no thumbnail")
        path = download(info["thumbnail_url"])
    except (youtube.YouTubeError, MediaError) as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    job = _new_job(db, user, source_type="youtube", platform="youtube", content_url=info["url"], local_path=str(path))
    enqueue_scan(job.id, background)
    return job


@router.get("/{job_id}", response_model=ScanJobOut)
def get_scan(job_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ScanJob:
    """Poll a scan job. Owners see only their own jobs; staff see all."""
    job = db.get(ScanJob, job_id)
    if not job or (user.role == Role.OWNER and job.submitted_by != user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Scan not found")
    return job
