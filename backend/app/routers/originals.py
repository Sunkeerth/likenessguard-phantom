"""
Original-content registration — the owner's own videos/images.

POST   /api/v1/originals          upload an original (video/image) + title + where you posted it
GET    /api/v1/originals          list my registered originals
DELETE /api/v1/originals/{id}     unregister one

Once registered, any scanned repost of it — even re-encoded, resized,
mirrored or AI-edited — opens a `content_reuse` case for the owner.
"""
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import OriginalContent, User
from ..schemas import OriginalOut
from ..security import get_current_user
from ..services.media import IMAGE_EXT, VIDEO_EXT, MediaError, storage_path
from ..services.pipeline import delete_original, register_original

router = APIRouter(prefix="/api/v1/originals", tags=["original content"])


@router.post("", response_model=OriginalOut, status_code=201)
async def upload_original(file: UploadFile = File(..., description="Your original video or image"),
                          title: str = Form(..., min_length=1, max_length=300),
                          original_url: str | None = Form(None, description="Where you first posted it"),
                          user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> OriginalContent:
    """Register content you created. The upload is fingerprinted, then the full file is deleted.

    The registration timestamp + file SHA-256 serve as evidence that you had
    this content first. Upload your highest-quality master copy.
    """
    ext = Path(file.filename or "").suffix.lower()
    if ext not in IMAGE_EXT | VIDEO_EXT:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, f"Unsupported file type '{ext}'")
    tmp = storage_path("tmp", f"{uuid.uuid4()}{ext}")
    limit, size = settings.max_upload_mb * 1024 * 1024, 0
    try:
        with open(tmp, "wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > limit:
                    raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "File too large")
                out.write(chunk)
        return register_original(db, user, tmp, title.strip(), original_url)
    except MediaError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    finally:
        tmp.unlink(missing_ok=True)  # only fingerprints + small keyframes are kept


@router.get("", response_model=list[OriginalOut])
def list_originals(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """List the originals I have registered, newest first."""
    return (db.query(OriginalContent).filter_by(owner_id=user.id)
            .order_by(OriginalContent.created_at.desc()).all())


@router.delete("/{content_id}", status_code=204)
def remove_original(content_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> None:
    """Stop protecting an original (its fingerprints are deleted)."""
    content = db.get(OriginalContent, content_id)
    if not content or content.owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Original not found")
    delete_original(db, content)
