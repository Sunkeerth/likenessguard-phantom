"""
Face enrollment.

POST /api/v1/enroll   upload 3–10 clear selfies (front + slight left/right angles)
"""
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import FaceTemplate, User
from ..schemas import EnrollOut
from ..security import get_current_user
from ..services.pipeline import enroll_photos

router = APIRouter(prefix="/api/v1/enroll", tags=["enrollment"])
MAX_PHOTOS = 10


@router.post("", response_model=EnrollOut)
async def enroll(photos: list[UploadFile] = File(..., description="1–10 face photos (jpg/png/webp)"),
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> EnrollOut:
    """Register the logged-in owner's face so the scanner can recognise them.

    Each photo must show exactly one clear face. Photos are converted into
    embeddings and then discarded — raw images are never stored.
    """
    if len(photos) > MAX_PHOTOS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Max {MAX_PHOTOS} photos per request")
    limit = 15 * 1024 * 1024
    data = []
    for p in photos:
        content = await p.read()
        if len(content) > limit:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"{p.filename} exceeds 15 MB")
        data.append((p.filename or "photo", content))
    accepted, rejected = enroll_photos(db, user, data)
    total = db.query(FaceTemplate).filter_by(user_id=user.id).count()
    return EnrollOut(accepted=accepted, rejected=rejected, total_templates=total)
