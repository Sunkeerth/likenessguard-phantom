"""
Application configuration.

All settings are read from environment variables (or a `.env` file) so the
same image can run in dev, staging and production without code changes.
See `.env.example` at the repo root for every supported variable.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central settings object. Field names map 1:1 to env vars (case-insensitive)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # ---- General -------------------------------------------------------
    app_name: str = "LikenessGuard"
    environment: str = "development"  # development | production
    public_base_url: str = "http://localhost:8000"  # used in decision links / emails
    cors_origins: str = "*"  # comma-separated list in production

    # ---- Storage -------------------------------------------------------
    database_url: str = "sqlite:///./likenessguard.db"
    qdrant_url: str = ":memory:"  # e.g. http://qdrant:6333 in docker
    qdrant_api_key: str | None = None
    qdrant_collection: str = "face_templates"
    storage_dir: str = "./storage"  # evidence frames, uploads, PDF reports
    max_upload_mb: int = 200

    # ---- Background jobs ----------------------------------------------
    use_celery: bool = False  # False = FastAPI BackgroundTasks (dev/tests)
    redis_url: str = "redis://localhost:6379/0"

    # ---- Security ------------------------------------------------------
    jwt_secret: str = "CHANGE-ME-IN-PRODUCTION"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60 * 12
    decision_link_hours: int = 72  # how long an Allow/Block email link stays valid

    # ---- Detection -----------------------------------------------------
    face_engine: str = "insightface"  # insightface | mock (mock = tests only)
    insightface_model: str = "buffalo_l"
    use_gpu: bool = False
    face_match_threshold: float = 0.45  # cosine similarity for "same person" (ArcFace)
    min_enroll_det_score: float = 0.70  # reject blurry / partial enrollment photos
    min_face_px: int = 80  # reject tiny faces at enrollment
    frames_per_video: int = 24  # frames sampled uniformly from each video
    min_matched_frames: int = 1  # frames a person must appear in to open a case
    deepfake_model_path: str | None = None  # ONNX classifier; None = human review decides
    deepfake_threshold: float = 0.60

    # ---- Original-content (re-upload / AI-edit) detection --------------
    original_frames_max: int = 400  # max keyframes fingerprinted per registered original
    original_fps_sample: float = 2.0  # keyframes per second of original video
    fingerprint_max_hamming: int = 20  # pHash candidate search radius (of 64 bits) — recall stage
    fingerprint_strict_hamming: int = 6  # this close = accept without verification (textureless frames)
    verify_min_inliers: int = 25  # ORB keypoints agreeing on one transform — precision stage
    verify_min_overlap: float = 0.50  # aligned repost must cover ≥50% of the original frame
    verify_min_agreement: float = 0.60  # ≥60% of overlapping pixels must match (edits change a region, not all)
    reuse_min_matched_frames: int = 3  # video frames that must match an original (images: 1)
    edit_pixel_threshold: int = 35  # grey-level difference treated as a real change (0–255)
    edit_min_ratio: float = 0.02  # ≥2% of the frame changed → "modified", else plain re-upload

    # ---- Protection: watermark, signed manifest, anti-AI cloak ---------
    watermark_canonical_width: int = 768  # embed/decode width → survives platform resizing
    watermark_scales: str = "0,48"  # strength for Y,U channels (0 = off); higher = more robust, less invisible
    watermark_max_bit_errors: int = 2  # bit errors repaired on decode (CRC + DB check guard false hits)
    signing_key_path: str | None = None  # Ed25519 PEM; auto-generated in dev, REQUIRED in production
    pq_signing_key_path: str | None = None  # ML-DSA-65 raw keypair; auto-generated in dev, REQUIRED in production
    field_encryption_key: str = "CHANGE-ME-IN-PRODUCTION"  # encrypts PII/notes at rest — see services/field_crypto.py
    cloak_enabled: bool = False  # anti-AI-edit cloak for photos (needs torch + diffusers, GPU advised)
    cloak_model: str = "stabilityai/sd-vae-ft-mse"  # image encoder targeted by the cloak
    cloak_eps: float = 0.06  # max per-pixel change (0..1 scale); higher = stronger but more visible
    cloak_steps: int = 100

    # ---- Publish gate (consent before an upload goes live) ------------
    usage_request_hours: int = 72  # pending requests auto-deny after this

    # ---- AI Agent ------------------------------------------------------
    anthropic_api_key: str | None = None   # claude-haiku-5-5 for agent brain
    groq_api_key:      str | None = None   # free alternative (Llama 3.3 70B)
    agent_enabled:     bool = True         # start background loop on boot
    agent_interval_minutes: int = 30       # how often the agent scans

    # ---- HuggingFace ML models -----------------------------------------
    # Deepfake detection (HuggingFace Transformers)
    hf_deepfake_enabled: bool = True
    hf_deepfake_model: str = "HoopitAI/video-deepfake-detection-GenD_CLIP_L_14_FF"
    # Set to "dima806/deepfake_vs_real_image_detection" for the lighter 72MB model
    hf_cache_dir: str | None = None  # None = ~/.cache/likenessguard_models

    # TrustMark neural watermark (adobe/trustmark — pip install trustmark)
    use_trustmark: bool = False   # True → use TrustMark; False → DWT-DCT-SVD
    trustmark_schema: str = "Q"  # Q (quality) or P (performance) or C (compatibility)

    # CLIP semantic content matching (openai/clip-vit-base-patch32)
    use_clip_matching: bool = True   # adds semantic similarity to fingerprint search
    clip_match_threshold: float = 0.80  # cosine similarity ≥ this → semantic match

    # ---- Integrations --------------------------------------------------
    youtube_api_key: str | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    mail_from: str = "alerts@likenessguard.local"
    push_webhook_url: str | None = None  # e.g. your FCM relay; optional

    @property
    def is_production(self) -> bool:
        """True when running with production hardening enabled."""
        return self.environment.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance (read env once per process)."""
    return Settings()


settings = get_settings()
