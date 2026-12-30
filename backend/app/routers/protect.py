"""
Protection endpoints.

Owner (JWT):
  POST /api/v1/protect                     upload photo/video → watermarked + signed copy to post
  POST /api/v1/protect/from-youtube        import a YouTube video by URL and protect it
  GET  /api/v1/protect/{id}/download       download the protected file
  GET  /api/v1/protect/{id}/certificate    signed ownership certificate (JSON)

Public (no auth):
  POST /api/v1/verify                      "Is this file protected? By whom? What are the terms?"
  GET  /.well-known/likenessguard-signing-key.pem       Ed25519 public key
  GET  /.well-known/likenessguard-pq-signing-key.txt    ML-DSA-65 (post-quantum) public key
"""
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse, PlainTextResponse
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import OriginalContent, User
from ..schemas import CertificateOut, ProtectOut, VerifyOut
from ..security import get_current_user
from ..services.media import IMAGE_EXT, VIDEO_EXT, MediaError, sample_frames, storage_path
from ..services.pipeline import find_original_matches
from ..services.protect import protect_content, protected_file_ext
from ..services.pq_signing import ALGORITHM as PQ_ALGORITHM, public_key_pq_b64
from ..services.signing import public_key_pem, verify_manifest
from ..services.watermark import decode_frames

router = APIRouter(tags=["protection"])


async def save_upload(file: UploadFile) -> Path:
    """Stream an upload to a temp file with type + size checks. Caller deletes it."""
    ext = Path(file.filename or "").suffix.lower()
    if ext not in IMAGE_EXT | VIDEO_EXT:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, f"Unsupported file type '{ext}'")
    tmp = storage_path("tmp", f"{uuid.uuid4()}{ext}")
    limit, size = settings.max_upload_mb * 1024 * 1024, 0
    with open(tmp, "wb") as out:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                out.close()
                tmp.unlink(missing_ok=True)
                raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "File too large")
            out.write(chunk)
    return tmp


def _own(db: Session, content_id: str, user: User) -> OriginalContent:
    """Load a protected original owned by `user`, else 404."""
    c = db.get(OriginalContent, content_id)
    if not c or c.owner_id != user.id or not c.protected_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Protected content not found")
    return c


def _protect_out(c: OriginalContent) -> ProtectOut:
    """Build the API response for a protected original."""
    return ProtectOut(id=c.id, title=c.title, media_type=c.media_type, mark_id=c.mark_id, cloaked=c.cloaked,
                      download_url=f"{settings.public_base_url}/api/v1/protect/{c.id}/download",
                      certificate=CertificateOut(manifest=c.manifest, signature=c.signature))


@router.post("/api/v1/protect/from-youtube", response_model=ProtectOut, status_code=201)
async def protect_from_youtube(
    youtube_url: str = Form(..., description="YouTube video URL you own"),
    title: str | None = Form(None, description="Custom title (defaults to video title)"),
    creator_handle: str | None = Form(None, max_length=100),
    cloak: bool = Form(False),
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> ProtectOut:
    """Download a YouTube video the owner created and protect it.

    Uses yt-dlp — only the owner should import their own content.
    """
    try:
        import yt_dlp  # noqa: F401
    except ImportError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "yt-dlp is not installed — run: pip install yt-dlp")

    from ..services.media import storage_path as _sp
    tmp_dir = _sp("tmp", "yt_import")
    tmp_dir.mkdir(parents=True, exist_ok=True)
    out_path = tmp_dir / "video.mp4"
    try:
        import yt_dlp as _ytdlp
        ydl_opts = {
            # Prefer a pre-merged mp4; if only separate streams exist, merge
            # them ourselves — yt-dlp uses `paths["temp"]` for the merge temp
            # file so the path stays inside our Windows-safe storage dir.
            "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best",
            "outtmpl": str(out_path),
            "paths": {"temp": str(tmp_dir)},
            "quiet": True,
            "no_warnings": True,
            "merge_output_format": "mp4",
        }
        with _ytdlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(youtube_url, download=True)
            video_title = (title or info.get("title") or "YouTube import")

        if not out_path.exists():
            # yt-dlp may have added an extension
            candidates = list(tmp_dir.glob("video.*"))
            if not candidates:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "yt-dlp could not save the video")
            out_path = candidates[0]

        content = protect_content(db, user, out_path, video_title.strip(), youtube_url, creator_handle, cloak)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            f"Could not download: {exc}") from exc
    finally:
        # clean up temp file (keep dir for reuse)
        for f in tmp_dir.glob("video*"):
            f.unlink(missing_ok=True)
    return _protect_out(content)


@router.post("/api/v1/protect", response_model=ProtectOut, status_code=201)
async def protect(file: UploadFile = File(..., description="Your photo or video, before posting it"),
                  title: str = Form(..., min_length=1, max_length=300),
                  original_url: str | None = Form(None, description="Where you will post / have posted it"),
                  creator_handle: str | None = Form(None, max_length=100, description="e.g. @yourhandle"),
                  cloak: bool = Form(False, description="Photos only: add the anti-AI-edit cloak"),
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ProtectOut:
    """Protect content BEFORE posting it.

    Returns a protected copy (invisible watermark + optional anti-AI cloak) and
    a signed ownership certificate. Post the protected copy, not the original:
    every copy of it then carries your ownership id, and re-uploads (even
    AI-edited) are held by the publish gate until you approve.
    """
    tmp = await save_upload(file)
    try:
        content = protect_content(db, user, tmp, title.strip(), original_url, creator_handle, cloak)
    except MediaError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    finally:
        tmp.unlink(missing_ok=True)
    return _protect_out(content)


@router.get("/api/v1/protect/{content_id}/download", response_class=FileResponse)
def download_protected(content_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Download the protected (watermarked) file to post on Instagram/YouTube."""
    c = _own(db, content_id, user)
    if not Path(c.protected_path).exists():
        raise HTTPException(status.HTTP_410_GONE, "Protected file was deleted; protect the content again")
    return FileResponse(c.protected_path, filename=f"{c.title[:60]}-protected{protected_file_ext(c)}")


@router.get("/api/v1/protect/{content_id}/certificate", response_model=CertificateOut)
def certificate(content_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The signed ownership certificate for one protected item."""
    c = _own(db, content_id, user)
    return CertificateOut(manifest=c.manifest, signature=c.signature)


@router.post("/api/v1/verify", response_model=VerifyOut)
async def verify(file: UploadFile = File(..., description="Any photo/video to check"),
                 db: Session = Depends(get_db)) -> VerifyOut:
    """PUBLIC. Check whether a file is protected content, and show its signed certificate.

    Anyone — a viewer, a platform, an AI company, a court — can use this. It
    never reveals the owner's account or email, only what the owner chose to
    put in the certificate (title, handle, terms).
    """
    tmp = await save_upload(file)
    try:
        frames = [f for _, f in sample_frames(tmp, 12)]
        ids = decode_frames(frames)
        found_by = "watermark"
        content = (db.query(OriginalContent).filter(OriginalContent.mark_id.in_(ids)).first() if ids else None)
        if content is None:  # watermark stripped? try the fingerprint
            matches = [m for m in find_original_matches(db, [(0.0, f) for f in frames]) if m.content.manifest]
            content = matches[0].content if matches else None
            found_by = "fingerprint"
    except MediaError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    finally:
        tmp.unlink(missing_ok=True)
    if content is None or not content.manifest:
        return VerifyOut(protected=False, message="No protected content found in this file")
    return VerifyOut(protected=True, found_by=found_by,
                     signature_valid=verify_manifest(content.manifest, content.signature or ""),
                     certificate=CertificateOut(manifest=content.manifest, signature=content.signature),
                     message="This content is protected. Re-use or AI modification needs the owner's consent.")


@router.get("/.well-known/likenessguard-signing-key.pem", response_class=PlainTextResponse)
def signing_key() -> str:
    """PUBLIC. Ed25519 public key to verify ownership certificates offline."""
    return public_key_pem()


@router.get("/.well-known/likenessguard-pq-signing-key.txt", response_class=PlainTextResponse)
def pq_signing_key() -> str:
    """PUBLIC. Post-quantum (ML-DSA-65 / FIPS 204) public key, base64.

    Every certificate's signature is a hybrid of this and the Ed25519 key
    above — both must verify. See services/pq_signing.py for why.
    """
    return f"algorithm: {PQ_ALGORITHM}\npublic_key_b64: {public_key_pq_b64()}\n"
