"""
Protect a photo/video BEFORE the owner posts it.

    upload ──► (optional) anti-AI cloak ──► invisible watermark (mark id)
           ──► register as original (fingerprints + keyframes)
           ──► signed ownership certificate (manifest + Ed25519 signature)
           ──► owner downloads the protected file and posts THAT on Instagram/YouTube

Afterwards, any copy of the post — even AI-edited — is identified by the
watermark and/or fingerprint, and the publish gate holds it until the
owner says Allow.
"""
from __future__ import annotations

import secrets
from datetime import timezone
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ..audit import audit
from ..config import settings
from ..models import OriginalContent, User
from .media import file_sha256, probe
from .pipeline import register_original
from .signing import sign_manifest
from .watermark import detect_in_file, embed_file as _dwt_embed_file


def embed_file(src, mark_id: int):
    """Route watermark embedding to TrustMark or DWT-DCT-SVD based on config."""
    if settings.use_trustmark:
        from .trustmark_wm import is_available as tm_available
        if tm_available():
            from .trustmark_wm import embed_frame as tm_embed
            import cv2, uuid
            from .media import IMAGE_EXT, VIDEO_EXT, storage_path
            from pathlib import Path
            ext = Path(src).suffix.lower()
            if ext in IMAGE_EXT:
                img = cv2.imread(str(src))
                from .watermark import encode_payload
                bits = encode_payload(mark_id)
                out = storage_path("protected", f"{uuid.uuid4()}{ext}")
                cv2.imwrite(str(out), tm_embed(img, mark_id, bits))
                return out
    return _dwt_embed_file(src, mark_id)
from .content_dna import compute_content_dna
from .merkle_chain import compute_merkle_root
from .phantom import run_phantom

DEFAULT_TERMS = {
    "ai_modification": "prohibited_without_owner_consent",
    "reupload": "prohibited_without_owner_consent",
    "ai_training": "prohibited",
}


def _new_mark_id(db: Session) -> int:
    """Random unused 31-bit mark id (random so ids can't be guessed or enumerated)."""
    while True:
        mid = secrets.randbelow(2**31 - 1) + 1
        if not db.query(OriginalContent.id).filter_by(mark_id=mid).first():
            return mid


def protect_content(db: Session, owner: User, upload: Path, title: str, original_url: str | None,
                    creator_handle: str | None, cloak: bool) -> OriginalContent:
    """Run the full protection pipeline on an uploaded file and return the registered original."""
    media_type, _ = probe(upload)
    original_sha = file_sha256(upload)

    # Someone else's protected content can't be re-protected under a new owner.
    existing = detect_in_file(upload)
    if existing and db.query(OriginalContent).filter(OriginalContent.mark_id.in_(existing),
                                                     OriginalContent.owner_id != owner.id).first():
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "This content is already protected by another user. Contact support to dispute.")

    source = upload
    cloaked = False
    if cloak:
        if media_type != "image":
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "The anti-AI cloak currently supports photos only")
        from .cloak import CloakUnavailable, cloak_file

        try:
            source = cloak_file(upload)
            cloaked = True
        except CloakUnavailable as e:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e))

    mark_id = _new_mark_id(db)
    protected = embed_file(source, mark_id)
    if source is not upload:
        source.unlink(missing_ok=True)

    content = register_original(db, owner, protected, title, original_url)  # fingerprints + anti-abuse checks
    content.mark_id = mark_id
    content.protected_path = str(protected)
    content.protected_sha256 = file_sha256(protected)
    content.cloaked = cloaked
    registered_at_iso = content.created_at.astimezone(timezone.utc).isoformat()

    # PHANTOM 7-layer protection stack
    phantom = run_phantom(
        file_path=protected,
        owner_id=owner.id,
        mark_id=mark_id,
        registered_at_iso=registered_at_iso,
        title=title,
        original_url=original_url,
    )
    dna    = phantom["content_dna_v2"]
    merkle = phantom["merkle_chain_v2"]

    content.manifest = {
        "type": "likenessguard.ownership.v3",
        "issuer": settings.app_name,
        "content_id": content.id,
        "mark_id": mark_id,
        "title": title,
        "creator_handle": creator_handle,
        "original_url": original_url,
        "media_type": media_type,
        "original_sha256": original_sha,
        "protected_sha256": content.protected_sha256,
        "registered_at": registered_at_iso,
        "anti_ai_cloak": cloaked,
        "terms": DEFAULT_TERMS,
        "content_dna": dna,
        "merkle_chain": merkle,
        "phantom": phantom,
        "protection_layers": phantom["protection_stack"] + ["ed25519_signature", "audit_trail"],
        "verify_url": f"{settings.public_base_url}/api/v1/verify",
    }
    content.signature = sign_manifest(content.manifest)
    audit(db, owner.id, "original.protect", "original", content.id, mark_id=mark_id, cloaked=cloaked)
    db.commit()
    return content


def protected_file_ext(content: OriginalContent) -> str:
    """File extension of the protected copy (for download names)."""
    return Path(content.protected_path or "").suffix or (".jpg" if content.media_type == "image" else ".mp4")

